
from app import app, db, Medicine, Department, DepartmentMedicine

def add_test_medicines():
    """Добавляет тестовые лекарства в базу данных"""
    
    with app.app_context():
        # Проверяем, есть ли уже лекарства
        if Medicine.query.count() > 0:
            print(f"В базе уже есть {Medicine.query.count()} лекарств. Добавление новых не требуется.")
            return
        
        # Список тестовых лекарств
        test_medicines = [
            {
                'name': 'Парацетамол',
                'dosage_form': 'Таблетки',
                'description': 'Жаропонижающее, обезболивающее. Применяется при головной боли, зубной боли, повышенной температуре.',
                'unit': 'таб',
                'quantity': 500,
                'min_quantity': 50,
                'manufacturer': 'Фармстандарт',
                'price': 50.0
            },
            {
                'name': 'Амоксициллин',
                'dosage_form': 'Капсулы',
                'description': 'Антибиотик широкого спектра действия. Применяется при бактериальных инфекциях.',
                'unit': 'капс',
                'quantity': 300,
                'min_quantity': 30,
                'manufacturer': 'Биосинтез',
                'price': 120.0
            },
            {
                'name': 'Но-шпа',
                'dosage_form': 'Таблетки',
                'description': 'Спазмолитик. Применяется при спазмах гладкой мускулатуры.',
                'unit': 'таб',
                'quantity': 200,
                'min_quantity': 40,
                'manufacturer': 'Хиноин',
                'price': 85.0
            },
            {
                'name': 'Лазолван',
                'dosage_form': 'Сироп',
                'description': 'Отхаркивающее средство. Применяется при кашле с трудноотделяемой мокротой.',
                'unit': 'мл',
                'quantity': 50,
                'min_quantity': 10,
                'manufacturer': 'Берингер Ингельхайм',
                'price': 250.0
            },
            {
                'name': 'Анальгин',
                'dosage_form': 'Ампулы',
                'description': 'Обезболивающее, жаропонижающее. Для инъекций.',
                'unit': 'амп',
                'quantity': 150,
                'min_quantity': 30,
                'manufacturer': 'Мосхимфармпрепараты',
                'price': 35.0
            },
            {
                'name': 'Активированный уголь',
                'dosage_form': 'Таблетки',
                'description': 'Энтеросорбент. Применяется при отравлениях, интоксикациях.',
                'unit': 'таб',
                'quantity': 1000,
                'min_quantity': 100,
                'manufacturer': 'Медисорб',
                'price': 15.0
            },
            {
                'name': 'Фурацилин',
                'dosage_form': 'Таблетки',
                'description': 'Антисептик. Для приготовления раствора для полоскания горла, промывания ран.',
                'unit': 'таб',
                'quantity': 200,
                'min_quantity': 40,
                'manufacturer': 'Биохимик',
                'price': 25.0
            },
            {
                'name': 'Валидол',
                'dosage_form': 'Таблетки',
                'description': 'Успокаивающее средство при болях в сердце, неврозах.',
                'unit': 'таб',
                'quantity': 300,
                'min_quantity': 50,
                'manufacturer': 'Фармстандарт',
                'price': 30.0
            },
            {
                'name': 'Цитрамон',
                'dosage_form': 'Таблетки',
                'description': 'Комбинированное обезболивающее. При головной боли, мигрени.',
                'unit': 'таб',
                'quantity': 400,
                'min_quantity': 60,
                'manufacturer': 'Фармстандарт',
                'price': 40.0
            },
            {
                'name': 'Димедрол',
                'dosage_form': 'Ампулы',
                'description': 'Антигистаминное. При аллергических реакциях.',
                'unit': 'амп',
                'quantity': 100,
                'min_quantity': 20,
                'manufacturer': 'Биохимик',
                'price': 45.0
            }
        ]
        
        # Получаем все отделения для распределения лекарств
        departments = Department.query.all()
        
        if not departments:
            print("Ошибка: Нет отделений в базе данных. Сначала запустите приложение.")
            return
        
        print(f"Найдено отделений: {len(departments)}")
        print("\nДобавление лекарств...")
        print("-" * 50)
        
        # Добавляем каждое лекарство
        for med_data in test_medicines:
            # Создаем лекарство
            medicine = Medicine(
                name=med_data['name'],
                dosage_form=med_data['dosage_form'],
                description=med_data['description'],
                unit=med_data['unit'],
                quantity=med_data['quantity'],
                min_quantity=med_data['min_quantity'],
                manufacturer=med_data['manufacturer'],
                price=med_data['price']
            )
            db.session.add(medicine)
            db.session.flush()  # Получаем ID лекарства
            
            # Распределяем лекарство по отделениям
            quantity_per_dept = med_data['quantity'] // len(departments)
            remainder = med_data['quantity'] % len(departments)
            
            for i, dept in enumerate(departments):
                # Распределяем остаток на первые отделения
                qty = quantity_per_dept + (1 if i < remainder else 0)
                
                dept_stock = DepartmentMedicine(
                    department_id=dept.id,
                    medicine_id=medicine.id,
                    quantity=qty
                )
                db.session.add(dept_stock)
            
            print(f"✓ {med_data['name']} - {med_data['quantity']} {med_data['unit']} (распределено по {len(departments)} отделениям)")
        
        # Сохраняем все изменения
        db.session.commit()
        
        print("-" * 50)
        print(f"\n✅ Успешно добавлено {len(test_medicines)} лекарств!")
        print(f"📊 Общее количество единиц: {sum(m['quantity'] for m in test_medicines)}")
        print("\nТеперь вы можете просматривать лекарства в разделе 'Медикаменты'")

def add_single_medicine():
    """Добавляет одно лекарство с возможностью ввода через консоль"""
    print("\n=== Добавление одного лекарства ===")
    
    name = input("Название лекарства: ")
    dosage_form = input("Лекарственная форма (Таблетки/Сироп/Ампулы и т.д.): ")
    description = input("Описание: ")
    unit = input("Единица измерения (таб/мл/амп/капс): ")
    quantity = int(input("Количество: "))
    min_quantity = int(input("Минимальный остаток: "))
    manufacturer = input("Производитель: ")
    price = float(input("Цена (₽): "))
    
    with app.app_context():
        # Проверяем, нет ли уже такого лекарства
        if Medicine.query.filter_by(name=name).first():
            print(f"Лекарство '{name}' уже существует!")
            return
        
        # Создаем лекарство
        medicine = Medicine(
            name=name,
            dosage_form=dosage_form,
            description=description,
            unit=unit,
            quantity=quantity,
            min_quantity=min_quantity,
            manufacturer=manufacturer,
            price=price
        )
        db.session.add(medicine)
        db.session.flush()
        
        # Распределяем по отделениям
        departments = Department.query.all()
        quantity_per_dept = quantity // len(departments)
        remainder = quantity % len(departments)
        
        for i, dept in enumerate(departments):
            qty = quantity_per_dept + (1 if i < remainder else 0)
            dept_stock = DepartmentMedicine(
                department_id=dept.id,
                medicine_id=medicine.id,
                quantity=qty
            )
            db.session.add(dept_stock)
        
        db.session.commit()
        print(f"\n✅ Лекарство '{name}' успешно добавлено!")

if __name__ == '__main__':
    print("=" * 50)
    print("   ДОБАВЛЕНИЕ ТЕСТОВЫХ ЛЕКАРСТВ")
    print("=" * 50)
    print("\nВыберите действие:")
    print("1 - Добавить все тестовые лекарства")
    print("2 - Добавить одно лекарство вручную")
    print("3 - Показать текущие лекарства")
    
    choice = input("\nВаш выбор (1/2/3): ").strip()
    
    if choice == '1':
        add_test_medicines()
    elif choice == '2':
        add_single_medicine()
    elif choice == '3':
        with app.app_context():
            medicines = Medicine.query.all()
            if medicines:
                print(f"\n📋 Текущие лекарства ({len(medicines)}):")
                print("-" * 50)
                for med in medicines:
                    print(f"  • {med.name} - {med.quantity} {med.unit} (мин: {med.min_quantity})")
            else:
                print("\n❌ Лекарства отсутствуют")
    else:
        print("Неверный выбор")