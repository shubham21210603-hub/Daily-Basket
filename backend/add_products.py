import app

# Format:
# category_id, product_name, brand, description, unit, price, stock

PRODUCTS = [
    # 1. Fruits & Vegetables (15)
    (1, "Apple", "Fresh Farm", "Fresh apples", "1 kg", 180, 50),
    (1, "Banana", "Fresh Farm", "Fresh bananas", "1 dozen", 60, 50),
    (1, "Orange", "Fresh Farm", "Fresh oranges", "1 kg", 100, 40),
    (1, "Mango", "Fresh Farm", "Fresh mangoes", "1 kg", 120, 30),
    (1, "Grapes", "Fresh Farm", "Fresh grapes", "500 g", 60, 40),
    (1, "Pomegranate", "Fresh Farm", "Fresh pomegranates", "1 kg", 180, 25),
    (1, "Watermelon", "Fresh Farm", "Fresh watermelon", "1 piece", 80, 20),
    (1, "Papaya", "Fresh Farm", "Fresh papaya", "1 piece", 60, 25),
    (1, "Onion", "Local Farm", "Fresh onions", "1 kg", 40, 100),
    (1, "Carrot", "Local Farm", "Fresh carrots", "500 g", 35, 50),
    (1, "Cucumber", "Local Farm", "Fresh cucumber", "500 g", 30, 50),
    (1, "Green Chilli", "Local Farm", "Fresh green chillies", "250 g", 20, 40),
    (1, "Capsicum", "Local Farm", "Fresh capsicum", "500 g", 50, 30),
    (1, "Cauliflower", "Local Farm", "Fresh cauliflower", "1 piece", 40, 30),
    (1, "Lemon", "Local Farm", "Fresh lemons", "250 g", 30, 40),

    # 2. Dairy & Eggs (15)
    (2, "Curd", "Amul", "Fresh curd", "500 g", 40, 40),
    (2, "Paneer", "Amul", "Fresh paneer", "200 g", 90, 30),
    (2, "Butter", "Amul", "Creamy butter", "100 g", 60, 30),
    (2, "Cheese Slices", "Amul", "Cheese slices", "200 g", 140, 25),
    (2, "Buttermilk", "Amul", "Refreshing buttermilk", "500 ml", 25, 40),
    (2, "Ghee", "Amul", "Pure cow ghee", "500 ml", 330, 20),
    (2, "Lassi", "Amul", "Sweet lassi", "200 ml", 25, 40),
    (2, "Flavoured Milk", "Amul", "Flavoured milk", "200 ml", 30, 35),
    (2, "Fresh Cream", "Amul", "Fresh dairy cream", "250 ml", 70, 20),
    (2, "Cheese Block", "Amul", "Cheese block", "200 g", 120, 20),
    (2, "Greek Yogurt", "Epigamia", "Creamy Greek yogurt", "90 g", 45, 20),
    (2, "Cheese Spread", "Amul", "Cheese spread", "200 g", 100, 20),
    (2, "Milk Powder", "Amul", "Milk powder", "500 g", 240, 20),
    (2, "Buttermilk Masala", "Amul", "Spiced buttermilk", "500 ml", 30, 25),
    (2, "Toned Milk", "Amul", "Toned milk", "500 ml", 32, 50),

    # 3. Staples (20)
    (3, "Toor Dal", "Local Brand", "Premium toor dal", "1 kg", 180, 50),
    (3, "Moong Dal", "Local Brand", "Premium moong dal", "1 kg", 140, 50),
    (3, "Masoor Dal", "Local Brand", "Red lentils", "1 kg", 110, 40),
    (3, "Urad Dal", "Local Brand", "Urad dal", "1 kg", 130, 40),
    (3, "Chana Dal", "Local Brand", "Split chickpeas", "1 kg", 100, 40),
    (3, "Sugar", "Local Brand", "Fine sugar", "1 kg", 50, 80),
    (3, "Tata Salt", "Tata", "Iodized salt", "1 kg", 28, 100),
    (3, "Sunflower Oil", "Fortune", "Refined sunflower oil", "1 L", 150, 40),
    (3, "Poha", "Local Brand", "Flattened rice", "1 kg", 65, 40),
    (3, "Besan", "Local Brand", "Gram flour", "1 kg", 100, 40),
    (3, "Sooji", "Local Brand", "Semolina", "500 g", 35, 40),
    (3, "Jaggery", "Local Brand", "Natural jaggery", "500 g", 45, 30),
    (3, "Rajma", "Local Brand", "Red kidney beans", "1 kg", 150, 30),
    (3, "Kabuli Chana", "Local Brand", "White chickpeas", "1 kg", 130, 30),
    (3, "Black Pepper", "Local Brand", "Black pepper", "100 g", 80, 20),
    (3, "Turmeric Powder", "Everest", "Turmeric powder", "100 g", 35, 30),
    (3, "Red Chilli Powder", "Everest", "Red chilli powder", "100 g", 40, 30),
    (3, "Coriander Powder", "Everest", "Coriander powder", "100 g", 35, 30),
    (3, "Basmati Rice Premium", "India Gate", "Premium basmati rice", "5 kg", 550, 30),
    (3, "Multigrain Atta", "Aashirvaad", "Multigrain wheat flour", "5 kg", 330, 30),

    # 4. Snacks (15)
    (4, "Kurkure", "Kurkure", "Masala snack", "75 g", 20, 50),
    (4, "Parle-G Biscuits", "Parle", "Glucose biscuits", "250 g", 30, 50),
    (4, "Good Day Biscuits", "Britannia", "Butter cookies", "200 g", 40, 40),
    (4, "Hide & Seek", "Parle", "Chocolate chip biscuits", "120 g", 40, 40),
    (4, "Aloo Bhujia", "Haldiram", "Crispy aloo bhujia", "200 g", 55, 30),
    (4, "Milk Chocolate", "Cadbury", "Milk chocolate bar", "80 g", 50, 40),
    (4, "Dark Chocolate", "Amul", "Dark chocolate bar", "150 g", 120, 25),
    (4, "Salted Peanuts", "Haldiram", "Roasted salted peanuts", "200 g", 50, 30),
    (4, "Nachos", "Doritos", "Crunchy nachos", "100 g", 50, 30),
    (4, "Cream Biscuits", "Britannia", "Cream-filled biscuits", "120 g", 30, 40),
    (4, "Popcorn", "Act II", "Ready-to-cook popcorn", "100 g", 50, 30),
    (4, "Banana Chips", "Local Brand", "Crispy banana chips", "200 g", 60, 25),
    (4, "Masala Peanuts", "Haldiram", "Spicy peanuts", "200 g", 55, 25),
    (4, "Chocolate Wafers", "Nestle", "Chocolate wafer snack", "100 g", 40, 30),
    (4, "Roasted Chana", "Local Brand", "Roasted gram", "200 g", 40, 30),

    # 5. Beverages (10)
    (5, "Coca-Cola", "Coca-Cola", "Carbonated soft drink", "750 ml", 40, 50),
    (5, "Sprite", "Sprite", "Lemon lime soft drink", "750 ml", 40, 50),
    (5, "Orange Juice", "Real", "Orange fruit juice", "1 L", 120, 30),
    (5, "Tea Powder", "Tata Tea", "Everyday tea", "250 g", 130, 40),
    (5, "Instant Coffee", "Nescafe", "Instant coffee", "100 g", 180, 30),
    (5, "Drinking Water", "Bisleri", "Packaged drinking water", "1 L", 20, 100),
    (5, "Mango Drink", "Maaza", "Mango beverage", "600 ml", 40, 40),
    (5, "Lemon Drink", "Limca", "Lemon beverage", "750 ml", 40, 40),
    (5, "Green Tea", "Tetley", "Green tea bags", "25 bags", 150, 25),
    (5, "Cocoa Powder", "Cadbury", "Cocoa powder", "100 g", 90, 20),

    # 6. Personal Care (10)
    (6, "Lux Soap", "Lux", "Bathing soap", "100 g", 35, 40),
    (6, "Dove Soap", "Dove", "Moisturizing soap", "100 g", 60, 40),
    (6, "Toothpaste", "Colgate", "Daily dental care", "150 g", 100, 40),
    (6, "Shampoo", "Clinic Plus", "Daily care shampoo", "180 ml", 120, 40),
    (6, "Coconut Hair Oil", "Parachute", "Coconut hair oil", "200 ml", 90, 30),
    (6, "Face Wash", "Himalaya", "Daily face wash", "100 ml", 130, 25),
    (6, "Hand Wash", "Dettol", "Liquid hand wash", "200 ml", 75, 30),
    (6, "Toothbrush", "Colgate", "Soft toothbrush", "1 piece", 30, 40),
    (6, "Body Lotion", "Nivea", "Moisturizing body lotion", "200 ml", 180, 25),
    (6, "Deodorant", "Nivea", "Daily use deodorant", "150 ml", 190, 25),

    # 7. Household (15)
    (7, "Laundry Detergent", "Surf Excel", "Clothes washing detergent", "1 kg", 150, 40),
    (7, "Toilet Cleaner", "Harpic", "Toilet cleaning liquid", "500 ml", 110, 30),
    (7, "Floor Cleaner", "Lizol", "Floor cleaning liquid", "500 ml", 110, 30),
    (7, "Garbage Bags", "Local Brand", "Household garbage bags", "30 pieces", 100, 30),
    (7, "Scrub Pad", "Local Brand", "Dish cleaning scrub pads", "3 pieces", 30, 40),
    (7, "Dishwash Bar", "Vim", "Dish cleaning bar", "200 g", 20, 40),
    (7, "Glass Cleaner", "Colin", "Glass cleaning spray", "500 ml", 110, 25),
    (7, "Fabric Conditioner", "Comfort", "Fabric softener", "860 ml", 180, 25),
    (7, "Room Freshener", "Godrej", "Room freshener spray", "220 ml", 150, 25),
    (7, "Kitchen Towels", "Local Brand", "Kitchen paper towels", "2 rolls", 80, 25),
    (7, "Dishwashing Gloves", "Local Brand", "Reusable cleaning gloves", "1 pair", 60, 20),
    (7, "Laundry Brush", "Local Brand", "Clothes cleaning brush", "1 piece", 45, 20),
    (7, "Floor Wiper", "Local Brand", "Floor cleaning wiper", "1 piece", 120, 20),
    (7, "Cleaning Cloth", "Local Brand", "Reusable cleaning cloth", "3 pieces", 60, 30),
    (7, "Dustpan", "Local Brand", "Household dustpan", "1 piece", 50, 20),
]


def main():
    db = app.get_db_connection()
    cursor = db.cursor()

    try:
        cursor.execute("SELECT category_id, category_name FROM categories")
        categories = dict(cursor.fetchall())

        added = 0
        skipped = 0

        for category_id, name, brand, description, unit, price, stock in PRODUCTS:
            if category_id not in categories:
                print(f"Skipped: category ID {category_id} not found")
                skipped += 1
                continue

            cursor.execute(
                """
                SELECT product_id
                FROM products
                WHERE category_id = %s
                  AND LOWER(TRIM(product_name)) = LOWER(TRIM(%s))
                LIMIT 1
                """,
                (category_id, name),
            )

            if cursor.fetchone():
                print(f"Already exists: {name}")
                skipped += 1
                continue

            cursor.execute(
                """
                INSERT INTO products
                (category_id, product_name, brand, description,
                 unit, price, discount_percent, min_order_qty, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    category_id, name, brand, description,
                    unit, price, 0, 1, "ACTIVE"
                ),
            )

            product_id = cursor.lastrowid

            cursor.execute(
                """
                INSERT INTO inventory
                (product_id, batch_number, quantity, minimum_stock)
                VALUES (%s, %s, %s, %s)
                """,
                (product_id, f"DB-{product_id}", stock, 10),
            )

            print(f"Added: {name} | Stock: {stock}")
            added += 1

        db.commit()
        print(f"\nFinished! Added: {added}, Skipped: {skipped}")

    except Exception:
        db.rollback()
        raise

    finally:
        cursor.close()
        db.close()


if __name__ == "__main__":
    main()