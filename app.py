from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime, date
from sqlalchemy import func
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-change-this-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///hospital.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# ========== НАСТРОЙКИ ДЛЯ ЗАГРУЗКИ ФОТО ==========
UPLOAD_FOLDER = 'static/uploads/avatars'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024  # 5MB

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
    role = db.Column(db.String(20), default='doctor')  # junior, middle, senior, admin
    position = db.Column(db.String(50))
    employee_code = db.Column(db.String(20), unique=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    email = db.Column(db.String(100))
    phone = db.Column(db.String(20))
    avatar = db.Column(db.String(200))
    
    # Связь с отделением для заведующих
    managed_department_id = db.Column(db.Integer, db.ForeignKey('department.id'))
    managed_department = db.relationship('Department', foreign_keys=[managed_department_id], uselist=False, backref='department_head')
    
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


class Department(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True)
    description = db.Column(db.Text)
    head_doctor_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    wards = db.relationship('Ward', backref='department', lazy=True)
    # Связь с заведующим отделением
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
    medications = db.relationship('Medication', backref='patient', lazy=True, cascade='all, delete-orphan')
    
    doctor = db.relationship('User', backref='patients')
    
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

# ==================== МАРШРУТЫ ====================

@app.route('/')
def index():
    news_list = News.query.filter_by(is_published=True).order_by(News.created_at.desc()).limit(6).all()
    total_beds = sum(ward.capacity for ward in Ward.query.all())
    total_patients = Patient.query.filter_by(discharge_date=None).count()
    total_doctors = User.query.filter_by(role='doctor').count()
    
    return render_template('index.html', 
                         news=news_list,
                         total_beds=total_beds,
                         total_patients=total_patients,
                         total_doctors=total_doctors,
                         user=current_user if current_user.is_authenticated else None)


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        full_name = request.form.get('full_name')
        specialty = request.form.get('specialty')
        role = request.form.get('role')
        employee_code = request.form.get('employee_code')
        managed_department_id = request.form.get('managed_department_id')
        
        if User.query.filter_by(username=username).first():
            flash('Пользователь с таким именем уже существует', 'danger')
            return redirect(url_for('register'))
        
        if User.query.filter_by(employee_code=employee_code).first():
            flash('Сотрудник с таким кодом уже зарегистрирован', 'danger')
            return redirect(url_for('register'))
        
        user = User(
            username=username,
            full_name=full_name,
            specialty=specialty,
            role=role,
            employee_code=employee_code
        )
        
        if role == 'senior' and managed_department_id:
            user.managed_department_id = int(managed_department_id)
        
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        
        flash('Регистрация успешна! Теперь вы можете войти', 'success')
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
    total_patients = Patient.query.filter_by(discharge_date=None).count()
    total_wards = Ward.query.count()
    occupied_beds = total_patients
    total_beds = sum(ward.capacity for ward in Ward.query.all())
    recent_patients = Patient.query.filter_by(discharge_date=None).order_by(Patient.admission_date.desc()).limit(5).all()
    
    return render_template('dashboard.html', 
                         total_patients=total_patients,
                         total_wards=total_wards,
                         occupied_beds=occupied_beds,
                         total_beds=total_beds,
                         recent_patients=recent_patients,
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
    user.full_name = request.form.get('full_name')
    user.specialty = request.form.get('specialty')
    user.email = request.form.get('email')
    user.phone = request.form.get('phone')
    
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


@app.route('/patients')
@login_required
def patients():
    patients = Patient.query.filter_by(discharge_date=None).all()
    return render_template('patients.html', patients=patients)


@app.route('/add_patient', methods=['GET', 'POST'])
@login_required
def add_patient():
    """Добавление нового пациента"""
    # Разрешаем только junior (младший медперсонал) и senior (старший медперсонал)
    if current_user.role not in ['junior', 'senior', 'admin']:
        flash('У вас нет прав для добавления пациентов. Доступно только младшему и старшему медперсоналу.', 'danger')
        return redirect(url_for('patients'))
    
    if request.method == 'POST':
        # Определяем лечащего врача
        doctor_id = None
        
        # Если пользователь - младший медперсонал, врач НЕ назначается (оставляем None)
        if current_user.role == 'junior':
            doctor_id = None  # Врач не назначается, будет назначен позже
        else:
            # Для старшего медперсонала и админа - выбор из списка
            doctor_id = request.form.get('doctor_id') if request.form.get('doctor_id') else None
        
        patient = Patient(
            first_name=request.form.get('first_name'),
            last_name=request.form.get('last_name'),
            patronymic=request.form.get('patronymic'),
            birth_date=datetime.strptime(request.form.get('birth_date'), '%Y-%m-%d').date() if request.form.get('birth_date') else None,
            diagnosis=request.form.get('diagnosis'),
            doctor_id=doctor_id,
            ward_id=int(request.form.get('ward_id')) if request.form.get('ward_id') else None
        )
        db.session.add(patient)
        db.session.commit()
        
        # Добавление лекарств - ТОЛЬКО для старшего медперсонала и админа
        # Младший медперсонал НЕ может назначать лекарства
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
    doctors = User.query.filter_by(role='middle').all()
    
    # Передаем информацию о роли пользователя в шаблон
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
    # Разрешаем только admin и senior
    if current_user.role not in ['admin', 'senior']:
        flash('У вас нет прав для редактирования карты пациента. Доступно только администраторам и старшему медперсоналу.', 'danger')
        return redirect(url_for('patient_detail', patient_id=patient_id))
    
    patient = Patient.query.get_or_404(patient_id)
    
    if request.method == 'POST':
        patient.last_name = request.form.get('last_name')
        patient.first_name = request.form.get('first_name')
        patient.patronymic = request.form.get('patronymic')
        patient.birth_date = datetime.strptime(request.form.get('birth_date'), '%Y-%m-%d').date() if request.form.get('birth_date') else None
        patient.diagnosis = request.form.get('diagnosis')
        patient.doctor_id = request.form.get('doctor_id') if request.form.get('doctor_id') else patient.doctor_id
        patient.ward_id = int(request.form.get('ward_id')) if request.form.get('ward_id') else None
        
        db.session.commit()
        flash('Данные пациента успешно обновлены!', 'success')
        return redirect(url_for('patient_detail', patient_id=patient.id))
    
    departments = Department.query.all()
    doctors = User.query.filter_by(role='middle').all()
    return render_template('edit_patient.html', patient=patient, departments=departments, doctors=doctors)


@app.route('/add_medication/<int:patient_id>', methods=['POST'])
@login_required
def add_medication(patient_id):
    patient = Patient.query.get_or_404(patient_id)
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


@app.route('/discharge/<int:patient_id>', methods=['GET', 'POST'])
@login_required
def discharge(patient_id):
    patient = Patient.query.get_or_404(patient_id)
    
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


@app.route('/search')
@login_required
def search():
    query = request.args.get('q', '')
    patients = []
    if query:
        patients = Patient.query.filter(
            (Patient.last_name.contains(query)) |
            (Patient.first_name.contains(query)) |
            (Patient.diagnosis.contains(query))
        ).all()
    return render_template('search.html', patients=patients, query=query)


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


@app.route('/news/<int:news_id>')
def view_news(news_id):
    news = News.query.get_or_404(news_id)
    return render_template('news_detail.html', news=news)


@app.route('/news/delete/<int:news_id>', methods=['POST'])
@login_required
def delete_news(news_id):
    if current_user.role != 'admin':
        flash('У вас нет прав для удаления новостей', 'danger')
        return redirect(url_for('index'))
    
    news = News.query.get_or_404(news_id)
    db.session.delete(news)
    db.session.commit()
    flash('Новость успешно удалена!', 'success')
    return redirect(url_for('index'))


# ==================== МЕДИКАМЕНТЫ ====================

@app.route('/medicines')
@login_required
def medicines():
    medicines = Medicine.query.order_by(Medicine.name).all()
    return render_template('medicines.html', medicines=medicines)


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
    # Только администратор может добавлять лекарства
    if current_user.role != 'admin':
        flash('У вас нет прав для добавления лекарств. Только администраторы могут добавлять новые лекарства.', 'danger')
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
    # Только администратор может редактировать лекарства
    if current_user.role != 'admin':
        flash('У вас нет прав для редактирования лекарств. Только администраторы могут редактировать информацию о лекарствах.', 'danger')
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
    # Только администратор может удалять лекарства
    if current_user.role != 'admin':
        flash('У вас нет прав для удаления лекарств. Только администраторы могут удалять лекарства.', 'danger')
        return redirect(url_for('medicines'))
    
    medicine = Medicine.query.get_or_404(medicine_id)
    db.session.delete(medicine)
    db.session.commit()
    flash('Лекарство удалено!', 'success')
    return redirect(url_for('medicines'))


@app.route('/medicines/transfer', methods=['GET', 'POST'])
@login_required
def transfer_medicine():
    """Перемещение лекарств между отделениями"""
    # Разрешаем только admin и senior (старший медперсонал)
    if current_user.role not in ['admin', 'senior']:
        flash('У вас нет прав для перемещения лекарств. Доступно только администраторам и старшему медперсоналу.', 'danger')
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
    """Обновление количества лекарства в отделении"""
    # Разрешаем только admin и senior (старший медперсонал)
    if current_user.role not in ['admin', 'senior']:
        flash('У вас нет прав для изменения остатков. Доступно только администраторам и старшему медперсоналу.', 'danger')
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
        {'name': 'Терапевтическое отделение', 'description': 'Лечение внутренних заболеваний', 'wards': 6, 'capacity': 4, 'floor_start': 1},
        {'name': 'Хирургическое отделение', 'description': 'Проведение оперативных вмешательств', 'wards': 4, 'capacity': 4, 'floor_start': 2},
        {'name': 'Кардиологическое отделение', 'description': 'Лечение сердечно-сосудистых заболеваний', 'wards': 4, 'capacity': 3, 'floor_start': 3},
        {'name': 'Неврологическое отделение', 'description': 'Лечение нервной системы', 'wards': 4, 'capacity': 4, 'floor_start': 3},
        {'name': 'Педиатрическое отделение', 'description': 'Лечение детей', 'wards': 4, 'capacity': 3, 'floor_start': 1},
        {'name': 'Травматологическое отделение', 'description': 'Лечение травм и переломов', 'wards': 4, 'capacity': 4, 'floor_start': 2},
        {'name': 'Инфекционное отделение', 'description': 'Лечение инфекционных заболеваний', 'wards': 3, 'capacity': 2, 'floor_start': 4},
        {'name': 'Реанимация и интенсивная терапия', 'description': 'Тяжелые пациенты', 'wards': 3, 'capacity': 1, 'floor_start': 4},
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
            for i in range(1, dept_data['wards'] + 1):
                floor = dept_data['floor_start'] + ((i - 1) // 2)
                ward = Ward(
                    number=f"{prefix}{i:03d}",
                    capacity=dept_data['capacity'],
                    floor=floor,
                    department_id=dept.id
                )
                db.session.add(ward)
            print(f"✓ Отделение '{dept_data['name']}' создано с {dept_data['wards']} палатами")
    
    db.session.commit()
    
    # Добавление тестовых новостей
    if News.query.count() == 0:
        test_news = [
            News(
                title='Открытие нового отделения кардиологии',
                content='Уважаемые пациенты! В нашей больнице открылось современное отделение кардиологии, оснащенное передовым оборудованием для диагностики и лечения сердечно-сосудистых заболеваний.',
                author_id=admin.id
            ),
            News(
                title='Бесплатная вакцинация от гриппа',
                content='В поликлинике началась бесплатная вакцинация от гриппа. Приглашаем всех желающих сделать прививку в часы работы прививочного кабинета.',
                author_id=admin.id
            ),
            News(
                title='Новый график работы в праздничные дни',
                content='Обращаем ваше внимание на изменение графика работы в праздничные дни. Прием вызовов скорой помощи осуществляется круглосуточно.',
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
    app.run(debug=False, host='0.0.0.0', port=10000)