from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime, date, timedelta
from sqlalchemy import func
import os
import re
import secrets

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-change-this-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///hospital.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# ========== НАСТРОЙКИ ДЛЯ ЗАГРУЗКИ ФОТО ==========
UPLOAD_FOLDER = 'static/uploads/avatars'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS
# ========== КОНЕЦ НАСТРОЕК ==========


db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'


# ==================== МОДЕЛИ ====================

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    full_name = db.Column(db.String(100), nullable=False)
    specialty = db.Column(db.String(100))
    role = db.Column(db.String(20), default='doctor')
    position = db.Column(db.String(50))
    employee_code = db.Column(db.String(20), unique=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    email = db.Column(db.String(100), unique=True)
    phone = db.Column(db.String(20))
    avatar = db.Column(db.String(200))
    reset_token = db.Column(db.String(100))
    reset_token_expiry = db.Column(db.DateTime)
    last_notification_view = db.Column(db.DateTime, default=datetime.utcnow)

    managed_department_id = db.Column(db.Integer, db.ForeignKey('department.id'))
    managed_department = db.relationship('Department', foreign_keys=[managed_department_id], uselist=False, backref='department_head')
    work_department_id = db.Column(db.Integer, db.ForeignKey('department.id'))
    work_department = db.relationship('Department', foreign_keys=[work_department_id], backref='employees')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def get_role_display(self):
        roles = {
            'junior': 'Младший медперсонал',
            'middle': 'Врач',
            'senior': 'Старший медперсонал',
            'admin': 'Администратор'
        }
        return roles.get(self.role, 'Врач')

    def generate_reset_token(self):
        import secrets
        self.reset_token = secrets.token_urlsafe(32)
        self.reset_token_expiry = datetime.utcnow() + timedelta(hours=24)
        return self.reset_token


class Department(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True)
    description = db.Column(db.Text)
    head_doctor_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    wards = db.relationship('Ward', backref='department', lazy=True)
    head_doctor = db.relationship('User', foreign_keys=[head_doctor_id], uselist=False, backref='headed_department')
    medicine_stocks = db.relationship('DepartmentMedicine', back_populates='department', cascade='all, delete-orphan')

    def total_beds(self):
        return sum(ward.capacity for ward in self.wards)

    def occupied_beds(self):
        return sum(ward.occupied_beds() for ward in self.wards)

    def free_beds(self):
        return self.total_beds() - self.occupied_beds()


class Ward(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    number = db.Column(db.String(10), unique=True, nullable=False)
    capacity = db.Column(db.Integer, default=4)
    floor = db.Column(db.Integer)
    department_id = db.Column(db.Integer, db.ForeignKey('department.id'))
    patients = db.relationship('Patient', backref='ward', lazy=True)

    def available_beds(self):
        occupied = Patient.query.filter_by(ward_id=self.id, discharge_date=None).count()
        return self.capacity - occupied

    def occupied_beds(self):
        return Patient.query.filter_by(ward_id=self.id, discharge_date=None).count()

    def get_patients(self):
        return Patient.query.filter_by(ward_id=self.id, discharge_date=None).all()


class Patient(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    first_name = db.Column(db.String(50), nullable=False)
    last_name = db.Column(db.String(50), nullable=False)
    patronymic = db.Column(db.String(50))
    birth_date = db.Column(db.Date)
    diagnosis = db.Column(db.Text)
    admission_date = db.Column(db.DateTime, default=datetime.utcnow)
    discharge_date = db.Column(db.DateTime)
    doctor_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    ward_id = db.Column(db.Integer, db.ForeignKey('ward.id'))
    department_id = db.Column(db.Integer, db.ForeignKey('department.id'))  # новое поле
    medications = db.relationship('Medication', backref='patient', lazy=True, cascade='all, delete-orphan')

    doctor = db.relationship('User', backref='patients')
    department = db.relationship('Department', backref='patients')

    def full_name(self):
        return f"{self.last_name} {self.first_name} {self.patronymic or ''}".strip()

    def age(self):
        if self.birth_date:
            today = date.today()
            return today.year - self.birth_date.year - ((today.month, today.day) < (self.birth_date.month, self.birth_date.day))
        return None


class Medication(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    dosage = db.Column(db.String(50))
    frequency = db.Column(db.String(100))
    start_date = db.Column(db.Date, default=date.today)
    end_date = db.Column(db.Date)
    notes = db.Column(db.Text)


class News(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    image_url = db.Column(db.String(500))
    author_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_published = db.Column(db.Boolean, default=True)

    author = db.relationship('User', backref='news')

    def short_content(self, length=150):
        return self.content[:length] + '...' if len(self.content) > length else self.content


class Medicine(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True)
    description = db.Column(db.Text)
    dosage_form = db.Column(db.String(50))
    unit = db.Column(db.String(20))
    quantity = db.Column(db.Integer, default=0)
    min_quantity = db.Column(db.Integer, default=10)
    price = db.Column(db.Float)
    manufacturer = db.Column(db.String(100))
    expiry_date = db.Column(db.Date)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    department_stocks = db.relationship('DepartmentMedicine', back_populates='medicine', cascade='all, delete-orphan')

    def __repr__(self):
        return self.name

    def is_low_stock(self):
        return self.quantity <= self.min_quantity


class DepartmentMedicine(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    department_id = db.Column(db.Integer, db.ForeignKey('department.id'), nullable=False)
    medicine_id = db.Column(db.Integer, db.ForeignKey('medicine.id'), nullable=False)
    quantity = db.Column(db.Integer, default=0)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    department = db.relationship('Department', back_populates='medicine_stocks')
    medicine = db.relationship('Medicine', back_populates='department_stocks')

    def __repr__(self):
        return f"{self.medicine.name} - {self.department.name}: {self.quantity}"


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# ==================== КОНТЕКСТНЫЙ ПРОЦЕССОР ДЛЯ УВЕДОМЛЕНИЙ ====================
@app.context_processor
def inject_notifications():
    """Добавляет данные уведомлений во все шаблоны с учетом отделения пользователя"""
    from datetime import datetime, timedelta

    if current_user.is_authenticated:
        yesterday = datetime.utcnow() - timedelta(days=1)

        # Базовый запрос для новых пациентов
        base_query = Patient.query.filter(
            Patient.discharge_date.is_(None),
            Patient.admission_date >= yesterday
        )

        # Определяем отделение пользователя
        user_department_id = None
        if current_user.role == 'senior':
            user_department_id = current_user.managed_department_id
        elif current_user.role in ['middle', 'junior']:
            user_department_id = current_user.work_department_id

        # Для администратора - все уведомления
        if current_user.role == 'admin':
            new_patients = base_query.all()
            new_patients_count = len(new_patients)
            recent_patients = base_query.order_by(Patient.admission_date.desc()).limit(5).all()

        # Для пользователей с отделением - уведомления из их отделения по department_id
        elif user_department_id and hasattr(Patient, 'department_id'):
            new_patients = base_query.filter(Patient.department_id == user_department_id).all()
            new_patients_count = len(new_patients)
            recent_patients = base_query.filter(Patient.department_id == user_department_id).order_by(Patient.admission_date.desc()).limit(5).all()

        # Для пользователей без отделения или без поля department_id
        else:
            new_patients = []
            new_patients_count = 0
            recent_patients = []

        # Подсчет непрочитанных
        last_view = current_user.last_notification_view
        if last_view:
            unread_count = len([p for p in new_patients if p.admission_date > last_view])
        else:
            unread_count = new_patients_count

        return {
            'new_patients_count': new_patients_count,
            'unread_notifications_count': unread_count,
            'recent_patients': recent_patients
        }

    return {
        'new_patients_count': 0,
        'unread_notifications_count': 0,
        'recent_patients': []
    }


# ==================== МАРШРУТЫ ====================

@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    news_list = News.query.filter_by(is_published=True).order_by(News.created_at.desc()).limit(6).all()
    total_beds = sum(ward.capacity for ward in Ward.query.all())
    patients_with_ward = Patient.query.filter(
        Patient.discharge_date.is_(None),
        Patient.ward_id.isnot(None)
    ).count()
    occupied_beds = patients_with_ward
    total_patients = Patient.query.filter_by(discharge_date=None).count()
    total_doctors = User.query.filter(User.role.in_(['middle', 'senior'])).count()

    return render_template('index.html',
                         news=news_list,
                         total_beds=total_beds,
                         occupied_beds=occupied_beds,
                         total_patients=total_patients,
                         total_doctors=total_doctors,
                         user=current_user if current_user.is_authenticated else None)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        full_name = request.form.get('full_name')
        specialty = request.form.get('specialty')
        employee_code = request.form.get('employee_code')
        email = request.form.get('email')
        managed_department_id = request.form.get('managed_department_id')

        if not username or not password or not full_name or not employee_code:
            flash('Пожалуйста, заполните все обязательные поля', 'danger')
            return redirect(url_for('register'))

        if password != confirm_password:
            flash('Пароли не совпадают', 'danger')
            return redirect(url_for('register'))

        if len(password) > 15:
            flash('Пароль не может быть длиннее 15 символов', 'danger')
            return redirect(url_for('register'))

        if not re.match(r'^[a-zA-Z0-9_]+$', password):
            flash('Пароль может содержать только латинские буквы, цифры и знак подчеркивания (_)', 'danger')
            return redirect(url_for('register'))

        if ' ' in password:
            flash('Пароль не может содержать пробелы', 'danger')
            return redirect(url_for('register'))

        if User.query.filter_by(username=username).first():
            flash('Пользователь с таким именем уже существует', 'danger')
            return redirect(url_for('register'))

        if email and User.query.filter_by(email=email).first():
            flash('Пользователь с таким email уже зарегистрирован', 'danger')
            return redirect(url_for('register'))

        code_numbers = re.sub(r'[^0-9]', '', employee_code)
        if not code_numbers:
            flash('Код сотрудника должен содержать цифры', 'danger')
            return redirect(url_for('register'))

        code_value = int(code_numbers)

        if 0 <= code_value <= 10:
            role = 'admin'
            role_display = 'Администратор'
        elif 11 <= code_value <= 1000:
            role = 'junior'
            role_display = 'Младший медперсонал'
        elif 1001 <= code_value <= 1500:
            role = 'middle'
            role_display = 'Врач'
        elif 1501 <= code_value <= 1700:
            role = 'senior'
            role_display = 'Старший медперсонал'
        else:
            flash('Код сотрудника не соответствует ни одной категории', 'danger')
            return redirect(url_for('register'))

        if User.query.filter_by(employee_code=employee_code).first():
            flash('Сотрудник с таким кодом уже зарегистрирован', 'danger')
            return redirect(url_for('register'))

        user = User(
            username=username,
            full_name=full_name,
            specialty=specialty,
            role=role,
            employee_code=employee_code,
            email=email
        )

        if role == 'senior' and managed_department_id:
            user.managed_department_id = int(managed_department_id)

        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        flash(f'Регистрация успешна! Вам назначена роль: {role_display}', 'success')
        return redirect(url_for('login'))

    departments = Department.query.all()
    return render_template('register.html', departments=departments)


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()

        if user and user.check_password(password):
            login_user(user)
            # Перенаправляем на панель управления
            return redirect(url_for('dashboard'))

        flash('Неверное имя пользователя или пароль', 'danger')

    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))


@app.route('/dashboard')
@login_required
def dashboard():
    # Всего активных пациентов (без даты выписки)
    total_patients = Patient.query.filter_by(discharge_date=None).count()

    # Общее количество коек во всех палатах
    total_beds = sum(ward.capacity for ward in Ward.query.all())

    # Количество пациентов, у которых есть палата (кто реально лежит)
    patients_with_ward = Patient.query.filter(
        Patient.discharge_date.is_(None),
        Patient.ward_id.isnot(None)
    ).count()

    # Занято мест = количество пациентов, у которых есть палата
    occupied_beds = patients_with_ward
    free_beds = total_beds - occupied_beds

    # Количество палат
    total_wards = Ward.query.count()

    # Для старшего медперсонала - дополнительная информация о его отделении
    senior_data = None
    if current_user.role == 'senior' and current_user.managed_department:
        dept = current_user.managed_department

        # Сотрудники отделения (младший и средний медперсонал, работающие в этом отделении)
        department_staff = User.query.filter(
            User.role.in_(['junior', 'middle']),
            User.work_department_id == dept.id
        ).all()

        # ID врачей отделения
        doctor_ids = [staff.id for staff in department_staff if staff.role == 'middle']

        # ID всех палат отделения
        ward_ids = [ward.id for ward in dept.wards]

        # Словарь для уникальных пациентов
        all_patients_dict = {}

        # 1. Пациенты, которые лежат в палатах этого отделения
        patients_in_wards = Patient.query.filter(
            Patient.discharge_date.is_(None),
            Patient.ward_id.in_(ward_ids)
        ).all()
        for patient in patients_in_wards:
            all_patients_dict[patient.id] = patient

        # 2. Пациенты, которые прикреплены к врачам этого отделения (даже без палаты)
        if doctor_ids:
            patients_with_doctors = Patient.query.filter(
                Patient.discharge_date.is_(None),
                Patient.doctor_id.in_(doctor_ids)
            ).all()
            for patient in patients_with_doctors:
                all_patients_dict[patient.id] = patient

        # 3. Пациенты, которые привязаны к отделению напрямую (через department_id)
        patients_by_department = Patient.query.filter(
            Patient.discharge_date.is_(None),
            Patient.department_id == dept.id
        ).all()
        for patient in patients_by_department:
            all_patients_dict[patient.id] = patient

        # Преобразуем словарь в список
        all_department_patients = list(all_patients_dict.values())

        # Сортируем по дате поступления (сначала новые)
        all_department_patients.sort(key=lambda x: x.admission_date, reverse=True)

        senior_data = {
            'department': dept,
            'staff': department_staff,
            'patients': all_department_patients,
            'staff_count': len(department_staff),
            'patients_count': len(all_department_patients),
            'total_beds': dept.total_beds(),
            'occupied_beds': dept.occupied_beds(),
            'free_beds': dept.free_beds()
        }

    return render_template('dashboard.html',
                         total_patients=total_patients,
                         total_wards=total_wards,
                         occupied_beds=occupied_beds,
                         free_beds=free_beds,
                         total_beds=total_beds,
                         senior_data=senior_data,
                         datetime=datetime)


@app.route('/profile')
@login_required
def profile():
    user = current_user
    total_patients = Patient.query.filter_by(doctor_id=user.id).count()
    discharged_patients = Patient.query.filter_by(doctor_id=user.id).filter(Patient.discharge_date.isnot(None)).count()
    active_patients = Patient.query.filter_by(doctor_id=user.id, discharge_date=None).all()

    total_medications = 0
    for patient in active_patients:
        total_medications += len(patient.medications)

    return render_template('profile.html',
                         user=user,
                         total_patients=total_patients,
                         discharged_patients=discharged_patients,
                         active_patients_count=len(active_patients),
                         total_medications=total_medications)


@app.route('/update_profile', methods=['POST'])
@login_required
def update_profile():
    user = current_user

    # Получаем значения из формы
    full_name = request.form.get('full_name')
    specialty = request.form.get('specialty')
    email = request.form.get('email')
    phone = request.form.get('phone')

    # Проверка уникальности email (исключая текущего пользователя)
    if email and User.query.filter(User.email == email, User.id != user.id).first():
        flash('Этот email уже используется другим пользователем', 'danger')
        return redirect(url_for('profile'))

    # Проверка уникальности телефона (исключая текущего пользователя)
    if phone and User.query.filter(User.phone == phone, User.id != user.id).first():
        flash('Этот телефон уже используется другим пользователем', 'danger')
        return redirect(url_for('profile'))

    # Обновляем только если значение не пустое
    if full_name:
        user.full_name = full_name

    if specialty is not None:
        user.specialty = specialty

    if email is not None:
        user.email = email

    if phone is not None:
        user.phone = phone

    # Обработка загрузки фото
    if 'avatar' in request.files:
        file = request.files['avatar']
        if file and file.filename and allowed_file(file.filename):
            filename = secure_filename(f"user_{user.id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{file.filename}")
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)

            if user.avatar and os.path.exists(os.path.join(app.config['UPLOAD_FOLDER'], user.avatar)):
                os.remove(os.path.join(app.config['UPLOAD_FOLDER'], user.avatar))

            user.avatar = filename
            flash('Фото профиля успешно обновлено!', 'success')
        elif file and file.filename:
            flash('Неподдерживаемый формат файла. Используйте PNG, JPG, JPEG, GIF или WEBP', 'danger')

    db.session.commit()
    flash('Профиль успешно обновлен!', 'success')
    return redirect(url_for('profile'))


@app.route('/change-password', methods=['GET', 'POST'])
@login_required
def change_password():
    if request.method == 'POST':
        old_password = request.form.get('old_password')
        new_password = request.form.get('new_password')
        confirm_password = request.form.get('confirm_password')

        # Проверка старого пароля
        if not current_user.check_password(old_password):
            flash('Неверный текущий пароль', 'danger')
            return redirect(url_for('change_password'))

        # Проверка нового пароля
        if not new_password:
            flash('Введите новый пароль', 'danger')
            return redirect(url_for('change_password'))

        # Проверка совпадения новых паролей
        if new_password != confirm_password:
            flash('Новые пароли не совпадают', 'danger')
            return redirect(url_for('change_password'))

        # Проверка, что новый пароль не совпадает со старым
        if new_password == old_password:
            flash('Новый пароль не может совпадать с текущим', 'danger')
            return redirect(url_for('change_password'))

        # Проверка длины пароля
        if len(new_password) > 15:
            flash('Пароль не может быть длиннее 15 символов', 'danger')
            return redirect(url_for('change_password'))

        if len(new_password) < 4:
            flash('Пароль должен быть не менее 4 символов', 'danger')
            return redirect(url_for('change_password'))

        # Проверка на запрещенные символы
        import re
        if not re.match(r'^[a-zA-Z0-9_]+$', new_password):
            flash('Пароль может содержать только латинские буквы, цифры и знак подчеркивания (_)', 'danger')
            return redirect(url_for('change_password'))

        if ' ' in new_password:
            flash('Пароль не может содержать пробелы', 'danger')
            return redirect(url_for('change_password'))

        # Обновляем пароль
        current_user.set_password(new_password)
        db.session.commit()

        flash('Пароль успешно изменен!', 'success')
        return redirect(url_for('profile'))

    return render_template('change_password.html')


@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    """Страница запроса на восстановление пароля"""
    if request.method == 'POST':
        email = request.form.get('email')
        user = User.query.filter_by(email=email).first()

        if not user:
            flash('Пользователь с таким email не найден', 'danger')
            return redirect(url_for('forgot_password'))

        # Генерируем токен
        token = user.generate_reset_token()
        db.session.commit()

        # Для демо показываем ссылку в flash-сообщении
        reset_url = url_for('reset_password', token=token, _external=True)
        flash(f'Ссылка для сброса пароля: {reset_url}', 'info')
        flash('В реальном проекте ссылка была бы отправлена на ваш email', 'warning')

        return redirect(url_for('login'))

    return render_template('forgot_password.html')


@app.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    """Страница сброса пароля по токену"""
    user = User.query.filter_by(reset_token=token).first()

    # Проверка существования токена и срока действия
    if not user or not user.reset_token_expiry or user.reset_token_expiry < datetime.utcnow():
        flash('Ссылка для сброса пароля недействительна или истекла', 'danger')
        return redirect(url_for('forgot_password'))

    if request.method == 'POST':
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')

        # Проверка совпадения паролей
        if password != confirm_password:
            flash('Пароли не совпадают', 'danger')
            return redirect(url_for('reset_password', token=token))

        # Проверка длины пароля
        if len(password) > 15:
            flash('Пароль не может быть длиннее 15 символов', 'danger')
            return redirect(url_for('reset_password', token=token))

        # Проверка на запрещенные символы
        import re
        if not re.match(r'^[a-zA-Z0-9_]+$', password):
            flash('Пароль может содержать только латинские буквы, цифры и знак подчеркивания (_)', 'danger')
            return redirect(url_for('reset_password', token=token))

        if ' ' in password:
            flash('Пароль не может содержать пробелы', 'danger')
            return redirect(url_for('reset_password', token=token))

        # Обновляем пароль
        user.set_password(password)
        user.reset_token = None
        user.reset_token_expiry = None
        db.session.commit()

        flash('Пароль успешно изменен! Теперь вы можете войти с новым паролем', 'success')
        return redirect(url_for('login'))

    return render_template('reset_password.html', token=token)


@app.route('/patients')
@login_required
def patients():
    patients = Patient.query.filter_by(discharge_date=None).all()
    return render_template('patients.html', patients=patients)

@app.route('/discharged-patients')
@login_required
def discharged_patients():
    """Страница с выписанными пациентами"""
    # Получаем всех выписанных пациентов
    discharged_patients = Patient.query.filter(Patient.discharge_date.isnot(None)).order_by(Patient.discharge_date.desc()).all()

    # Статистика
    total_discharged = len(discharged_patients)

    # Подсчет по месяцам (для графика)
    monthly_stats = {}
    for patient in discharged_patients:
        if patient.discharge_date:
            month_key = patient.discharge_date.strftime('%B %Y')
            monthly_stats[month_key] = monthly_stats.get(month_key, 0) + 1

    # Подсчет по отделениям
    department_stats = {}
    for patient in discharged_patients:
        if patient.ward and patient.ward.department:
            dept_name = patient.ward.department.name
            department_stats[dept_name] = department_stats.get(dept_name, 0) + 1

    return render_template('discharged_patients.html',
                         patients=discharged_patients,
                         total_discharged=total_discharged,
                         monthly_stats=monthly_stats,
                         department_stats=department_stats)


@app.route('/add_patient', methods=['GET', 'POST'])
@login_required
def add_patient():
    """Добавление нового пациента"""
    # Разрешаем только junior (младший медперсонал) и senior (старший медперсонал)
    if current_user.role not in ['junior', 'senior', 'admin']:
        flash('У вас нет прав для добавления пациентов. Доступно только младшему и старшему медперсоналу.', 'danger')
        return redirect(url_for('patients'))

    if request.method == 'POST':
        # Функция для безопасного парсинга даты
        def parse_date(date_string):
            if not date_string:
                return None
            try:
                date_obj = datetime.strptime(date_string, '%Y-%m-%d').date()
                if date_obj.year < 1900 or date_obj.year > 2100:
                    flash('Некорректный год рождения. Допустимый диапазон: 1900-2100', 'danger')
                    return None
                return date_obj
            except ValueError:
                flash('Некорректный формат даты', 'danger')
                return None

        # Определяем лечащего врача
        doctor_id = None

        # Если пользователь - младший медперсонал, врач НЕ назначается
        if current_user.role == 'junior':
            doctor_id = None
        else:
            # Для старшего медперсонала и админа - выбор из списка
            selected_doctor = request.form.get('doctor_id')
            if selected_doctor == 'self':
                if current_user.role == 'senior':
                    doctor_id = current_user.id
                else:
                    flash('Администратор не может быть назначен лечащим врачом', 'danger')
                    return redirect(url_for('add_patient'))
            elif selected_doctor:
                doctor_id = int(selected_doctor)
            else:
                doctor_id = None

        # Парсим дату рождения
        birth_date = parse_date(request.form.get('birth_date'))
        if birth_date is None and request.form.get('birth_date'):
            return redirect(url_for('add_patient'))

        # Получаем отделение и палату
        department_id = request.form.get('department_id')
        ward_id = None

        # Если выбрана палата, проверяем ее принадлежность отделению и свободные места
        if request.form.get('ward_id'):
            ward_id = int(request.form.get('ward_id'))
            ward = Ward.query.get(ward_id)
            if ward:
                # Проверяем, что палата принадлежит выбранному отделению
                if department_id and ward.department_id != int(department_id):
                    flash('Выбранная палата не принадлежит выбранному отделению', 'danger')
                    return redirect(url_for('add_patient'))
                # Проверяем наличие свободных мест
                if ward.available_beds() <= 0:
                    flash(f'В палате {ward.number} нет свободных мест', 'danger')
                    return redirect(url_for('add_patient'))
            else:
                flash('Выбранная палата не найдена', 'danger')
                return redirect(url_for('add_patient'))

        # Создаем пациента
        patient = Patient(
            first_name=request.form.get('first_name'),
            last_name=request.form.get('last_name'),
            patronymic=request.form.get('patronymic'),
            birth_date=birth_date,
            diagnosis=request.form.get('diagnosis'),
            doctor_id=doctor_id,
            ward_id=ward_id,
            department_id=int(department_id) if department_id else None  # ← сохраняем отделение
        )
        db.session.add(patient)
        db.session.commit()

        # Добавление лекарств - ТОЛЬКО для старшего медперсонала и админа
        if current_user.role in ['admin', 'senior']:
            med_names = request.form.getlist('med_name[]')
            med_dosages = request.form.getlist('med_dosage[]')
            med_frequencies = request.form.getlist('med_frequency[]')

            for i in range(len(med_names)):
                if med_names[i]:
                    med = Medication(
                        patient_id=patient.id,
                        name=med_names[i],
                        dosage=med_dosages[i] if i < len(med_dosages) else '',
                        frequency=med_frequencies[i] if i < len(med_frequencies) else ''
                    )
                    db.session.add(med)

        db.session.commit()

        if current_user.role == 'junior':
            flash('Пациент успешно добавлен. Лечащий врач и лекарства не назначены. Назначьте врача и лекарства позже в карте пациента.', 'info')
        else:
            flash('Пациент успешно добавлен', 'success')

        return redirect(url_for('patients'))

    departments = Department.query.all()
    # Получаем список врачей: middle (обычные врачи) и senior (старший медперсонал)
    doctors = User.query.filter(User.role.in_(['middle', 'senior'])).all()
    if current_user.role == 'admin':
        doctors = [d for d in doctors if d.id != current_user.id]

    return render_template('add_patient.html',
                         departments=departments,
                         doctors=doctors,
                         user_role=current_user.role)


@app.route('/patient/<int:patient_id>')
@login_required
def patient_detail(patient_id):
    patient = Patient.query.get_or_404(patient_id)
    return render_template('patient_detail.html', patient=patient)


@app.route('/patient/edit/<int:patient_id>', methods=['GET', 'POST'])
@login_required
def edit_patient(patient_id):
    """Редактирование карты пациента (только для старшего медперсонала и админа)"""
    if current_user.role not in ['admin', 'senior']:
        flash('У вас нет прав для редактирования карты пациента', 'danger')
        return redirect(url_for('patient_detail', patient_id=patient_id))

    patient = Patient.query.get_or_404(patient_id)
    old_ward_id = patient.ward_id

    if request.method == 'POST':
        patient.last_name = request.form.get('last_name')
        patient.first_name = request.form.get('first_name')
        patient.patronymic = request.form.get('patronymic')

        birth_date_str = request.form.get('birth_date')
        if birth_date_str:
            try:
                patient.birth_date = datetime.strptime(birth_date_str, '%Y-%m-%d').date()
            except ValueError:
                flash('Некорректный формат даты', 'danger')
                return redirect(url_for('edit_patient', patient_id=patient.id))
        else:
            patient.birth_date = None

        patient.diagnosis = request.form.get('diagnosis')

        # Лечащий врач
        selected_doctor = request.form.get('doctor_id')
        if selected_doctor == 'self':
            if current_user.role == 'senior':
                patient.doctor_id = current_user.id
            else:
                flash('Администратор не может быть лечащим врачом', 'danger')
                return redirect(url_for('edit_patient', patient_id=patient.id))
        elif selected_doctor:
            patient.doctor_id = int(selected_doctor)
        else:
            patient.doctor_id = None

        # Отделение
        department_id = request.form.get('department_id')
        if department_id:
            patient.department_id = int(department_id)
        else:
            patient.department_id = None

        # Палата
        new_ward_id = request.form.get('ward_id')
        if new_ward_id:
            new_ward_id = int(new_ward_id)
            if new_ward_id != old_ward_id:
                ward = Ward.query.get(new_ward_id)
                if ward and ward.available_beds() <= 0:
                    flash(f'В палате {ward.number} нет свободных мест', 'danger')
                    return redirect(url_for('edit_patient', patient_id=patient.id))
            patient.ward_id = new_ward_id
        else:
            patient.ward_id = None

        db.session.commit()
        flash('Данные пациента успешно обновлены!', 'success')
        return redirect(url_for('patient_detail', patient_id=patient.id))

    departments = Department.query.all()
    doctors = User.query.filter(User.role.in_(['middle', 'senior'])).all()
    if current_user.role == 'admin':
        doctors = [d for d in doctors if d.id != current_user.id]

    return render_template('edit_patient.html', patient=patient, departments=departments, doctors=doctors)


@app.route('/add_medication/<int:patient_id>', methods=['POST'])
@login_required
def add_medication(patient_id):
    patient = Patient.query.get_or_404(patient_id)

    # Проверка: нельзя добавлять лекарства выписанному пациенту
    if patient.discharge_date is not None:
        flash('Нельзя назначать лекарства выписанному пациенту', 'danger')
        return redirect(url_for('patient_detail', patient_id=patient.id))

    if current_user.role not in ['admin', 'senior', 'middle']:
        flash('У вас нет прав для добавления лекарств', 'danger')
        return redirect(url_for('patient_detail', patient_id=patient.id))

    if current_user.role == 'middle' and patient.doctor_id != current_user.id:
        flash('Вы можете назначать лекарства только своим пациентам', 'danger')
        return redirect(url_for('patient_detail', patient_id=patient.id))

    med = Medication(
        patient_id=patient.id,
        name=request.form.get('name'),
        dosage=request.form.get('dosage'),
        frequency=request.form.get('frequency'),
        notes=request.form.get('notes')
    )
    db.session.add(med)
    db.session.commit()
    flash('Лекарство добавлено', 'success')
    return redirect(url_for('patient_detail', patient_id=patient.id))


@app.route('/medication/edit/<int:medication_id>', methods=['POST'])
@login_required
def edit_medication(medication_id):
    med = Medication.query.get_or_404(medication_id)
    patient = Patient.query.get(med.patient_id)

    if current_user.role not in ['admin', 'senior', 'middle']:
        flash('У вас нет прав для редактирования лекарств', 'danger')
        return redirect(url_for('patient_detail', patient_id=patient.id))

    if current_user.role == 'middle' and patient.doctor_id != current_user.id:
        flash('Вы можете редактировать лекарства только своих пациентов', 'danger')
        return redirect(url_for('patient_detail', patient_id=patient.id))

    med.name = request.form.get('name')
    med.dosage = request.form.get('dosage')
    med.frequency = request.form.get('frequency')
    med.notes = request.form.get('notes')

    db.session.commit()
    flash('Лекарство обновлено', 'success')
    return redirect(url_for('patient_detail', patient_id=patient.id))


@app.route('/medication/delete/<int:medication_id>', methods=['POST'])
@login_required
def delete_medication(medication_id):
    med = Medication.query.get_or_404(medication_id)
    patient = Patient.query.get(med.patient_id)

    if current_user.role not in ['admin', 'senior', 'middle']:
        flash('У вас нет прав для удаления лекарств', 'danger')
        return redirect(url_for('patient_detail', patient_id=patient.id))

    if current_user.role == 'middle' and patient.doctor_id != current_user.id:
        flash('Вы можете удалять лекарства только своих пациентов', 'danger')
        return redirect(url_for('patient_detail', patient_id=patient.id))

    db.session.delete(med)
    db.session.commit()
    flash('Лекарство удалено', 'success')
    return redirect(url_for('patient_detail', patient_id=patient.id))


@app.route('/discharge/<int:patient_id>', methods=['GET', 'POST'])
@login_required
def discharge(patient_id):
    patient = Patient.query.get_or_404(patient_id)

    if current_user.role not in ['admin', 'senior', 'middle']:
        flash('У вас нет прав для выписки пациентов', 'danger')
        return redirect(url_for('patient_detail', patient_id=patient_id))

    if request.method == 'POST':
        patient.discharge_date = datetime.utcnow()
        db.session.commit()
        flash(f'Пациент {patient.full_name()} выписан', 'success')
        return redirect(url_for('patients'))

    return render_template('discharge.html', patient=patient)


@app.route('/wards')
@login_required
def wards():
    departments = Department.query.all()
    departments_data = []

    for dept in departments:
        wards_in_dept = Ward.query.filter_by(department_id=dept.id).all()
        wards_data = []
        for ward in wards_in_dept:
            patients_in_ward = Patient.query.filter_by(ward_id=ward.id, discharge_date=None).all()
            wards_data.append({
                'ward': ward,
                'patients': patients_in_ward,
                'available': ward.available_beds()
            })

        departments_data.append({
            'department': dept,
            'wards': wards_data,
            'total_beds': dept.total_beds(),
            'occupied_beds': dept.occupied_beds(),
            'free_beds': dept.free_beds()
        })

    return render_template('wards.html', departments=departments_data)


@app.route('/ward/<int:ward_id>')
@login_required
def ward_detail(ward_id):
    ward = Ward.query.get_or_404(ward_id)
    patients = Patient.query.filter_by(ward_id=ward_id, discharge_date=None).all()

    total_beds = ward.capacity
    occupied = len(patients)
    free = total_beds - occupied

    return render_template('ward_detail.html',
                         ward=ward,
                         patients=patients,
                         total_beds=total_beds,
                         occupied=occupied,
                         free=free)


@app.route('/search')
@login_required
def search():
    """Поиск среди активных пациентов"""
    query = request.args.get('q', '')
    patients = []
    if query:
        # Ищем только активных пациентов (без даты выписки)
        patients = Patient.query.filter(
            (Patient.last_name.contains(query)) |
            (Patient.first_name.contains(query)) |
            (Patient.diagnosis.contains(query)),
            Patient.discharge_date.is_(None)  # Только активные
        ).all()
    return render_template('search.html', patients=patients, query=query)


@app.route('/search-discharged')
@login_required
def search_discharged():
    """Поиск среди выписанных пациентов"""
    query = request.args.get('q', '')
    patients = []
    if query:
        # Ищем только выписанных пациентов
        patients = Patient.query.filter(
            (Patient.last_name.contains(query)) |
            (Patient.first_name.contains(query)) |
            (Patient.diagnosis.contains(query)),
            Patient.discharge_date.isnot(None)  # Только выписанные
        ).order_by(Patient.discharge_date.desc()).all()
    return render_template('search_discharged.html', patients=patients, query=query)


@app.route('/print_report/<int:patient_id>')
@login_required
def print_report(patient_id):
    patient = Patient.query.get_or_404(patient_id)
    return render_template('print_report.html', patient=patient, datetime=datetime)


@app.route('/news/add', methods=['GET', 'POST'])
@login_required
def add_news():
    if current_user.role != 'admin':
        flash('У вас нет прав для добавления новостей', 'danger')
        return redirect(url_for('index'))

    if request.method == 'POST':
        news = News(
            title=request.form.get('title'),
            content=request.form.get('content'),
            image_url=request.form.get('image_url'),
            author_id=current_user.id,
            is_published=True
        )
        db.session.add(news)
        db.session.commit()
        flash('Новость успешно добавлена!', 'success')
        return redirect(url_for('index'))

    return render_template('add_news.html')

@app.route('/news/edit/<int:news_id>', methods=['GET', 'POST'])
@login_required
def edit_news(news_id):
    """Редактирование новости (только для администратора)"""
    if current_user.role != 'admin':
        flash('У вас нет прав для редактирования новостей', 'danger')
        return redirect(url_for('news_list'))

    news = News.query.get_or_404(news_id)

    if request.method == 'POST':
        news.title = request.form.get('title')
        news.content = request.form.get('content')
        news.image_url = request.form.get('image_url')
        news.is_published = 'is_published' in request.form

        db.session.commit()
        flash('Новость успешно обновлена!', 'success')
        return redirect(url_for('news_list'))

    return render_template('edit_news.html', news=news)


@app.route('/news/<int:news_id>')
def view_news(news_id):
    news = News.query.get_or_404(news_id)
    return render_template('news_detail.html', news=news)

@app.route('/news')
def news_list():
    """Страница со всеми новостями"""
    all_news = News.query.filter_by(is_published=True).order_by(News.created_at.desc()).all()
    return render_template('news_list.html', news=all_news)


@app.route('/news/delete/<int:news_id>', methods=['POST'])
@login_required
def delete_news(news_id):
    if current_user.role != 'admin':
        flash('У вас нет прав для удаления новостей', 'danger')
        return redirect(url_for('index'))

    news = News.query.get_or_404(news_id)
    db.session.delete(news)
    db.session.commit()
    flash('Новость удалена', 'success')
    return redirect(url_for('index'))


@app.route('/medicines')
@login_required
def medicines():
    """Страница со списком всех медикаментов"""
    # Получаем параметр поиска из URL
    search_query = request.args.get('search', '').strip()

    if search_query:
        # Поиск по названию, производителю или форме
        medicines = Medicine.query.filter(
            (Medicine.name.ilike(f'%{search_query}%')) |
            (Medicine.manufacturer.ilike(f'%{search_query}%')) |
            (Medicine.dosage_form.ilike(f'%{search_query}%'))
        ).order_by(Medicine.name).all()
    else:
        medicines = Medicine.query.order_by(Medicine.name).all()

    # Статистика
    total_quantity = sum(m.quantity for m in medicines)
    low_stock_count = sum(1 for m in medicines if m.is_low_stock())

    return render_template('medicines.html',
                         medicines=medicines,
                         search_query=search_query,
                         total_quantity=total_quantity,
                         low_stock_count=low_stock_count)

@app.route('/medicines/departments')
@login_required
def medicines_by_department():
    departments = Department.query.all()
    departments_data = []

    for dept in departments:
        medicines_data = []
        for stock in dept.medicine_stocks:
            medicines_data.append({
                'medicine': stock.medicine,
                'quantity': stock.quantity
            })
        medicines_data.sort(key=lambda x: x['medicine'].name)
        total_quantity = sum(item['quantity'] for item in medicines_data)

        departments_data.append({
            'department': dept,
            'medicines': medicines_data,
            'total_medicines': len(medicines_data),
            'total_quantity': total_quantity
        })

    return render_template('medicines_by_department.html', departments=departments_data)


@app.route('/medicines/add', methods=['GET', 'POST'])
@login_required
def add_medicine():
    if current_user.role != 'admin':
        flash('У вас нет прав для добавления лекарств', 'danger')
        return redirect(url_for('medicines'))

    if request.method == 'POST':
        existing = Medicine.query.filter_by(name=request.form.get('name')).first()
        if existing:
            flash('Лекарство с таким названием уже существует', 'danger')
            return redirect(url_for('add_medicine'))

        medicine = Medicine(
            name=request.form.get('name'),
            description=request.form.get('description'),
            dosage_form=request.form.get('dosage_form'),
            unit=request.form.get('unit'),
            quantity=int(request.form.get('quantity', 0)),
            min_quantity=int(request.form.get('min_quantity', 10)),
            price=float(request.form.get('price', 0)) if request.form.get('price') else None,
            manufacturer=request.form.get('manufacturer'),
            expiry_date=datetime.strptime(request.form.get('expiry_date'), '%Y-%m-%d').date() if request.form.get('expiry_date') else None
        )
        db.session.add(medicine)
        db.session.commit()

        departments = Department.query.all()
        for dept in departments:
            dept_stock = DepartmentMedicine(
                department_id=dept.id,
                medicine_id=medicine.id,
                quantity=0
            )
            db.session.add(dept_stock)

        db.session.commit()
        flash('Лекарство успешно добавлено!', 'success')
        return redirect(url_for('medicines'))

    return render_template('add_medicine.html')


@app.route('/medicines/edit/<int:medicine_id>', methods=['GET', 'POST'])
@login_required
def edit_medicine(medicine_id):
    if current_user.role != 'admin':
        flash('У вас нет прав для редактирования лекарств', 'danger')
        return redirect(url_for('medicines'))

    medicine = Medicine.query.get_or_404(medicine_id)

    if request.method == 'POST':
        medicine.name = request.form.get('name')
        medicine.description = request.form.get('description')
        medicine.dosage_form = request.form.get('dosage_form')
        medicine.unit = request.form.get('unit')
        medicine.quantity = int(request.form.get('quantity', 0))
        medicine.min_quantity = int(request.form.get('min_quantity', 10))
        medicine.price = float(request.form.get('price', 0)) if request.form.get('price') else None
        medicine.manufacturer = request.form.get('manufacturer')
        if request.form.get('expiry_date'):
            medicine.expiry_date = datetime.strptime(request.form.get('expiry_date'), '%Y-%m-%d').date()

        db.session.commit()
        flash('Лекарство успешно обновлено!', 'success')
        return redirect(url_for('medicines'))

    return render_template('edit_medicine.html', medicine=medicine)


@app.route('/medicines/delete/<int:medicine_id>', methods=['POST'])
@login_required
def delete_medicine(medicine_id):
    if current_user.role != 'admin':
        flash('У вас нет прав для удаления лекарств', 'danger')
        return redirect(url_for('medicines'))

    medicine = Medicine.query.get_or_404(medicine_id)
    db.session.delete(medicine)
    db.session.commit()
    flash('Лекарство удалено!', 'success')
    return redirect(url_for('medicines'))


@app.route('/medicines/transfer', methods=['GET', 'POST'])
@login_required
def transfer_medicine():
    if current_user.role not in ['admin', 'senior']:
        flash('У вас нет прав для перемещения лекарств', 'danger')
        return redirect(url_for('medicines_by_department'))

    if request.method == 'POST':
        medicine_id = request.form.get('medicine_id')
        from_dept_id = request.form.get('from_department')
        to_dept_id = request.form.get('to_department')
        quantity = int(request.form.get('quantity'))

        from_stock = DepartmentMedicine.query.filter_by(
            department_id=from_dept_id, medicine_id=medicine_id
        ).first()

        to_stock = DepartmentMedicine.query.filter_by(
            department_id=to_dept_id, medicine_id=medicine_id
        ).first()

        if not to_stock:
            to_stock = DepartmentMedicine(
                department_id=to_dept_id,
                medicine_id=medicine_id,
                quantity=0
            )
            db.session.add(to_stock)

        if from_stock and from_stock.quantity >= quantity:
            from_stock.quantity -= quantity
            to_stock.quantity += quantity
            db.session.commit()
            flash(f'Перемещено {quantity} ед. лекарства', 'success')
        else:
            flash('Недостаточно лекарства в отделении', 'danger')

        return redirect(url_for('medicines_by_department'))

    medicines = Medicine.query.all()
    departments = Department.query.all()
    return render_template('transfer_medicine.html', medicines=medicines, departments=departments)


@app.route('/medicines/update_stock/<int:medicine_id>/<int:department_id>', methods=['POST'])
@login_required
def update_department_stock(medicine_id, department_id):
    if current_user.role not in ['admin', 'senior']:
        flash('У вас нет прав для изменения остатков', 'danger')
        return redirect(url_for('medicines_by_department'))

    stock = DepartmentMedicine.query.filter_by(
        department_id=department_id, medicine_id=medicine_id
    ).first()

    if not stock:
        stock = DepartmentMedicine(
            department_id=department_id,
            medicine_id=medicine_id,
            quantity=0
        )
        db.session.add(stock)

    stock.quantity = int(request.form.get('quantity', 0))
    db.session.commit()
    flash('Количество обновлено!', 'success')
    return redirect(url_for('medicines_by_department'))


@app.route('/admin/users')
@login_required
def admin_users():
    """Страница управления сотрудниками (только для админа)"""
    if current_user.role != 'admin':
        flash('У вас нет доступа к этой странице', 'danger')
        return redirect(url_for('dashboard'))

    # Получаем параметр поиска из URL
    search_query = request.args.get('search', '').strip()

    if search_query:
        # Поиск по фамилии (полному имени) или имени пользователя
        users = User.query.filter(
            (User.full_name.ilike(f'%{search_query}%')) |
            (User.username.ilike(f'%{search_query}%'))
        ).all()
    else:
        users = User.query.all()

    return render_template('admin_users.html', users=users, search_query=search_query)


@app.route('/admin/users/create', methods=['GET', 'POST'])
@login_required
def admin_create_user():
    """Создание сотрудника администратором"""
    if current_user.role != 'admin':
        flash('У вас нет доступа', 'danger')
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        full_name = request.form.get('full_name')
        specialty = request.form.get('specialty')
        role = request.form.get('role')
        employee_code = request.form.get('employee_code')
        email = request.form.get('email')
        phone = request.form.get('phone')
        managed_department_id = request.form.get('managed_department_id')
        work_department_id = request.form.get('work_department_id')

        # Проверка уникальности username
        if User.query.filter_by(username=username).first():
            flash('Имя пользователя уже существует', 'danger')
            return redirect(url_for('admin_create_user'))

        # Проверка уникальности employee_code
        if User.query.filter_by(employee_code=employee_code).first():
            flash('Код сотрудника уже существует', 'danger')
            return redirect(url_for('admin_create_user'))

        # Проверка уникальности email
        if email and User.query.filter_by(email=email).first():
            flash('Email уже используется', 'danger')
            return redirect(url_for('admin_create_user'))

        # Проверка уникальности телефона
        if phone and User.query.filter_by(phone=phone).first():
            flash('Телефон уже используется другим пользователем', 'danger')
            return redirect(url_for('admin_create_user'))

        user = User(
            username=username,
            full_name=full_name,
            specialty=specialty,
            role=role,
            employee_code=employee_code,
            email=email,
            phone=phone
        )

        if role == 'senior' and managed_department_id:
            user.managed_department_id = int(managed_department_id)

        if role in ['junior', 'middle'] and work_department_id:
            user.work_department_id = int(work_department_id)

        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        flash(f'Сотрудник {full_name} успешно создан!', 'success')
        return redirect(url_for('admin_users'))

    departments = Department.query.all()
    return render_template('admin_create_user.html', departments=departments)

@app.route('/admin/users/edit/<int:user_id>', methods=['GET', 'POST'])
@login_required
def admin_edit_user(user_id):
    """Редактирование сотрудника администратором"""
    if current_user.role != 'admin':
        flash('У вас нет доступа', 'danger')
        return redirect(url_for('dashboard'))

    user = User.query.get_or_404(user_id)

    if request.method == 'POST':
        new_phone = request.form.get('phone')
        new_email = request.form.get('email')

        # Проверка уникальности email (исключая текущего пользователя)
        if new_email and User.query.filter(User.email == new_email, User.id != user.id).first():
            flash('Email уже используется другим пользователем', 'danger')
            return redirect(url_for('admin_edit_user', user_id=user.id))

        # Проверка уникальности телефона (исключая текущего пользователя)
        if new_phone and User.query.filter(User.phone == new_phone, User.id != user.id).first():
            flash('Телефон уже используется другим пользователем', 'danger')
            return redirect(url_for('admin_edit_user', user_id=user.id))

        user.full_name = request.form.get('full_name')
        user.specialty = request.form.get('specialty')
        user.role = request.form.get('role')
        user.email = new_email
        user.phone = new_phone

        # Смена пароля
        new_password = request.form.get('new_password')
        if new_password:
            import re
            if len(new_password) > 15:
                flash('Пароль не может быть длиннее 15 символов', 'danger')
                return redirect(url_for('admin_edit_user', user_id=user.id))
            if not re.match(r'^[a-zA-Z0-9_]+$', new_password):
                flash('Пароль может содержать только латинские буквы, цифры и знак подчеркивания (_)', 'danger')
                return redirect(url_for('admin_edit_user', user_id=user.id))
            if ' ' in new_password:
                flash('Пароль не может содержать пробелы', 'danger')
                return redirect(url_for('admin_edit_user', user_id=user.id))
            user.set_password(new_password)
            flash(f'Пароль для {user.full_name} успешно изменен!', 'success')

        # Обновление руководимого отделения
        managed_department_id = request.form.get('managed_department_id')
        if user.role == 'senior' and managed_department_id:
            user.managed_department_id = int(managed_department_id)
        elif user.role != 'senior':
            user.managed_department_id = None

        # Обновление отделения работы
        work_department_id = request.form.get('work_department_id')
        if user.role in ['middle', 'junior'] and work_department_id:
            user.work_department_id = int(work_department_id)
        elif user.role not in ['middle', 'junior']:
            user.work_department_id = None

        db.session.commit()
        flash('Данные сотрудника обновлены', 'success')
        return redirect(url_for('admin_users'))

    departments = Department.query.all()
    return render_template('admin_edit_user.html', user=user, departments=departments)


@app.route('/admin/users/delete/<int:user_id>', methods=['POST'])
@login_required
def admin_delete_user(user_id):
    if current_user.role != 'admin':
        flash('У вас нет доступа', 'danger')
        return redirect(url_for('dashboard'))

    user = User.query.get_or_404(user_id)

    if user.id == current_user.id:
        flash('Вы не можете удалить свой аккаунт', 'danger')
        return redirect(url_for('admin_users'))

    db.session.delete(user)
    db.session.commit()
    flash(f'Сотрудник {user.full_name} удален', 'success')
    return redirect(url_for('admin_users'))


@app.route('/check-code-unique')
def check_code_unique():
    code = request.args.get('code', '')
    if not code:
        return jsonify({'unique': True})

    user = User.query.filter_by(employee_code=code).first()
    return jsonify({'unique': user is None})

@app.route('/check-username-unique')
def check_username_unique():
    """Проверка уникальности имени пользователя (AJAX)"""
    username = request.args.get('username', '')
    if not username:
        return jsonify({'unique': True})

    user = User.query.filter_by(username=username).first()
    return jsonify({'unique': user is None})

@app.route('/check-phone-unique')
def check_phone_unique():
    """Проверка уникальности телефона (AJAX)"""
    phone = request.args.get('phone', '')
    user_id = request.args.get('user_id', 0)

    if not phone:
        return jsonify({'unique': True})

    if user_id and int(user_id) > 0:
        user = User.query.filter(User.phone == phone, User.id != int(user_id)).first()
    else:
        user = User.query.filter_by(phone=phone).first()

    return jsonify({'unique': user is None})

@app.route('/staff/profile/<int:user_id>')
@login_required
def staff_profile(user_id):
    """Просмотр профиля сотрудника (для старшего медперсонала)"""
    user = User.query.get_or_404(user_id)

    # Проверка прав: старший медперсонал может смотреть только сотрудников своего отделения
    if current_user.role == 'senior':
        if current_user.managed_department_id:
            # Проверяем, что сотрудник работает в отделении старшего
            if user.role in ['junior', 'middle'] and user.work_department_id != current_user.managed_department_id:
                flash('Вы можете просматривать только профили сотрудников вашего отделения', 'danger')
                return redirect(url_for('dashboard'))
            # Заведующий не может смотреть профили других заведующих
            if user.role == 'senior' and user.id != current_user.id:
                flash('Вы можете просматривать только профили сотрудников вашего отделения', 'danger')
                return redirect(url_for('dashboard'))
        else:
            flash('У вас нет назначенного отделения', 'danger')
            return redirect(url_for('dashboard'))
    elif current_user.role == 'admin':
        # Администратор может смотреть любой профиль
        pass
    else:
        flash('У вас нет прав для просмотра этого профиля', 'danger')
        return redirect(url_for('dashboard'))

    # Статистика по сотруднику (для врачей)
    total_patients = Patient.query.filter_by(doctor_id=user.id).count()
    active_patients = Patient.query.filter_by(doctor_id=user.id, discharge_date=None).count()
    discharged_patients = total_patients - active_patients

    # Подсчет назначенных лекарств (для врачей)
    total_medications = 0
    if user.role == 'middle':
        patients = Patient.query.filter_by(doctor_id=user.id, discharge_date=None).all()
        for patient in patients:
            total_medications += len(patient.medications)

    return render_template('staff_profile.html',
                         staff=user,
                         total_patients=total_patients,
                         active_patients=active_patients,
                         discharged_patients=discharged_patients,
                         total_medications=total_medications,
                         can_edit=False)  # Запрещаем редактирование

@app.route('/get_wards_by_department/<int:department_id>')
@login_required
def get_wards_by_department(department_id):
    """Возвращает список палат для выбранного отделения (AJAX)"""
    department = Department.query.get_or_404(department_id)
    wards = []
    for ward in department.wards:
        wards.append({
            'id': ward.id,
            'number': ward.number,
            'capacity': ward.capacity,
            'floor': ward.floor,
            'available': ward.available_beds()
        })
    return jsonify({'wards': wards})

@app.route('/mark-notifications-read', methods=['POST'])
@login_required
def mark_notifications_read():
    """Отмечает уведомления как прочитанные"""
    current_user.last_notification_view = datetime.utcnow()
    db.session.commit()
    return jsonify({'success': True})



# ==================== ИНИЦИАЛИЗАЦИЯ БАЗЫ ДАННЫХ ====================

with app.app_context():
    db.create_all()

    # Создание администратора
    admin = User.query.filter_by(username='admin').first()
    if not admin:
        admin = User(username='admin', full_name='Администратор', specialty='admin', role='admin', employee_code='ADMIN-001')
        admin.set_password('admin123')
        db.session.add(admin)
        db.session.commit()
        print("✓ Администратор создан: admin/admin123")
    else:
        print("✓ Администратор уже существует")

    # Данные отделений
    departments_data = [
        {'name': 'Терапевтическое отделение', 'description': 'Лечение внутренних заболеваний', 'wards': 6, 'capacity': 4, 'floor': 1},
        {'name': 'Хирургическое отделение', 'description': 'Проведение оперативных вмешательств', 'wards': 4, 'capacity': 4, 'floor': 2},
        {'name': 'Кардиологическое отделение', 'description': 'Лечение сердечно-сосудистых заболеваний', 'wards': 4, 'capacity': 3, 'floor': 3},
        {'name': 'Неврологическое отделение', 'description': 'Лечение нервной системы', 'wards': 4, 'capacity': 4, 'floor': 3},
        {'name': 'Педиатрическое отделение', 'description': 'Лечение детей', 'wards': 4, 'capacity': 3, 'floor': 1},
        {'name': 'Травматологическое отделение', 'description': 'Лечение травм и переломов', 'wards': 4, 'capacity': 4, 'floor': 2},
        {'name': 'Инфекционное отделение', 'description': 'Лечение инфекционных заболеваний', 'wards': 3, 'capacity': 2, 'floor': 4},
        {'name': 'Реанимация и интенсивная терапия', 'description': 'Тяжелые пациенты', 'wards': 3, 'capacity': 1, 'floor': 4},
    ]

    prefixes = {
        'Терапевтическое отделение': 'Т',
        'Хирургическое отделение': 'Х',
        'Кардиологическое отделение': 'К',
        'Неврологическое отделение': 'Н',
        'Педиатрическое отделение': 'П',
        'Травматологическое отделение': 'ТР',
        'Инфекционное отделение': 'И',
        'Реанимация и интенсивная терапия': 'Р',
    }

    # Создание отделений и палат
    for dept_data in departments_data:
        dept = Department.query.filter_by(name=dept_data['name']).first()
        if not dept:
            dept = Department(
                name=dept_data['name'],
                description=dept_data['description'],
                head_doctor_id=admin.id
            )
            db.session.add(dept)
            db.session.flush()

            prefix = prefixes[dept_data['name']]
            floor = dept_data['floor']
            for i in range(1, dept_data['wards'] + 1):
                ward = Ward(
                    number=f"{prefix}{i:03d}",
                    capacity=dept_data['capacity'],
                    floor=floor,
                    department_id=dept.id
                )
                db.session.add(ward)
            print(f"✓ Отделение '{dept_data['name']}' создано с {dept_data['wards']} палатами на {floor} этаже")

    db.session.commit()

    # Добавление тестовых новостей
    if News.query.count() == 0:
        test_news = [
            News(
                title='Открытие нового отделения кардиологии',
                content='Уважаемые пациенты! В нашей больнице открылось современное отделение кардиологии...',
                author_id=admin.id
            ),
            News(
                title='Бесплатная вакцинация от гриппа',
                content='В поликлинике началась бесплатная вакцинация от гриппа...',
                author_id=admin.id
            ),
            News(
                title='Новый график работы в праздничные дни',
                content='Обращаем ваше внимание на изменение графика работы...',
                author_id=admin.id
            )
        ]
        db.session.add_all(test_news)
        db.session.commit()
        print("✓ Добавлены тестовые новости")

    print("\n" + "="*50)
    print("База данных успешно инициализирована!")
    print("="*50)


if __name__ == '__main__':
    import os
    # Для Render используем gunicorn, для локальной разработки - flask
    if os.environ.get('RENDER'):
        # На Render используется gunicorn, эта часть не выполняется
        pass
    else:
        app.run(debug=True)
