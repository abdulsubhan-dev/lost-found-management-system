from flask import Flask, render_template, request, redirect, url_for, session, flash
import mysql.connector
from dotenv import load_dotenv
from werkzeug.utils import secure_filename
import os

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "lost_found_secret_key")

UPLOAD_FOLDER = os.path.join("static", "uploads")
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def get_db_connection():
    connection = mysql.connector.connect(
        host=os.getenv("MYSQLHOST") or os.getenv("DB_HOST"),
        port=int(os.getenv("MYSQLPORT") or os.getenv("DB_PORT") or 3306),
        user=os.getenv("MYSQLUSER") or os.getenv("DB_USER"),
        password=os.getenv("MYSQLPASSWORD") or os.getenv("DB_PASSWORD"),
        database=os.getenv("MYSQLDATABASE") or os.getenv("DB_NAME")
    )
    return connection


@app.before_request
def require_login():
    allowed_routes = ["login", "static"]

    if request.endpoint in allowed_routes or request.endpoint is None:
        return

    if "user_id" not in session:
        return redirect(url_for("login"))

    admin_only_routes = [
        "dashboard",
        "users",
        "add_user",
        "edit_user",
        "deactivate_user",
        "activate_user",
        "reports",
        "return_records",
        "notifications",
        "mark_notification_read",
        "mark_all_notifications_read",
        "categories",
        "edit_category",
        "delete_category",
        "locations",
        "edit_location",
        "delete_location",
        "claims",
        "update_claim_status",
        "mark_returned",
        "edit_lost_item",
        "delete_lost_item",
        "edit_found_item",
        "delete_found_item"
    ]

    if session.get("role_name") != "Admin" and request.endpoint in admin_only_routes:
        return redirect(url_for("student_dashboard"))


@app.route("/login", methods=["GET", "POST"])
def login():
    try:
        if request.method == "POST":
            email = request.form["email"]
            password = request.form["password"]

            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)

            query = """
            SELECT users.*, roles.role_name
            FROM users
            JOIN roles ON users.role_id = roles.role_id
            WHERE users.email = %s
            AND users.password = %s
            AND users.status = 'Active'
            """

            cursor.execute(query, (email, password))
            user = cursor.fetchone()

            cursor.close()
            connection.close()

            if user:
                session["user_id"] = user["user_id"]
                session["full_name"] = user["full_name"]
                session["role_name"] = user["role_name"]

                if user["role_name"] == "Admin":
                    return redirect(url_for("dashboard"))
                else:
                    return redirect(url_for("student_dashboard"))
            else:
                return render_template("login.html", error="Invalid email or password")

        return render_template("login.html")

    except Exception as e:
        return f"""
        <h1>Login Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/student-dashboard")
def student_dashboard():
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        user_id = session["user_id"]

        cursor.execute(
            "SELECT COUNT(*) AS total FROM lost_items WHERE user_id = %s",
            (user_id,)
        )
        my_lost_items = cursor.fetchone()["total"]

        cursor.execute(
            "SELECT COUNT(*) AS total FROM found_items WHERE user_id = %s",
            (user_id,)
        )
        my_found_items = cursor.fetchone()["total"]

        cursor.execute(
            "SELECT COUNT(*) AS total FROM claim_requests WHERE claimant_user_id = %s",
            (user_id,)
        )
        my_claims = cursor.fetchone()["total"]

        cursor.execute(
            "SELECT COUNT(*) AS total FROM found_items WHERE status IN ('Pending', 'Approved', 'Claimed')"
        )
        available_found_items = cursor.fetchone()["total"]

        cursor.close()
        connection.close()

        stats = {
            "my_lost_items": my_lost_items,
            "my_found_items": my_found_items,
            "my_claims": my_claims,
            "available_found_items": available_found_items
        }

        return render_template("student_dashboard.html", stats=stats)

    except Exception as e:
        return f"""
        <h1>Student Dashboard Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/")
def dashboard():
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("SELECT COUNT(*) AS total FROM users")
        total_users = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM lost_items")
        total_lost_items = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM found_items")
        total_found_items = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM claim_requests")
        total_claims = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM notifications WHERE is_read = FALSE")
        unread_notifications = cursor.fetchone()["total"]

        cursor.execute("""
            SELECT 
                lost_items.lost_item_id,
                lost_items.item_name,
                lost_items.lost_date,
                lost_items.status,
                users.full_name AS reported_by,
                locations.location_name,
                img.image_path
            FROM lost_items
            JOIN users ON lost_items.user_id = users.user_id
            JOIN locations ON lost_items.location_id = locations.location_id
            LEFT JOIN (
                SELECT lost_item_id, MIN(image_path) AS image_path
                FROM item_images
                WHERE lost_item_id IS NOT NULL
                GROUP BY lost_item_id
            ) img ON img.lost_item_id = lost_items.lost_item_id
            ORDER BY lost_items.lost_item_id DESC
            LIMIT 5
        """)
        recent_lost = cursor.fetchall()

        cursor.execute("""
            SELECT 
                found_items.found_item_id,
                found_items.item_name,
                found_items.found_date,
                found_items.status,
                users.full_name AS found_by,
                locations.location_name,
                img.image_path
            FROM found_items
            JOIN users ON found_items.user_id = users.user_id
            JOIN locations ON found_items.location_id = locations.location_id
            LEFT JOIN (
                SELECT found_item_id, MIN(image_path) AS image_path
                FROM item_images
                WHERE found_item_id IS NOT NULL
                GROUP BY found_item_id
            ) img ON img.found_item_id = found_items.found_item_id
            ORDER BY found_items.found_item_id DESC
            LIMIT 5
        """)
        recent_found = cursor.fetchall()

        cursor.close()
        connection.close()

        stats = {
            "total_users": total_users,
            "total_lost_items": total_lost_items,
            "total_found_items": total_found_items,
            "total_claims": total_claims,
            "unread_notifications": unread_notifications
        }

        return render_template(
            "index.html",
            stats=stats,
            recent_lost=recent_lost,
            recent_found=recent_found
        )

    except Exception as e:
        return f"""
        <h1>Dashboard Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/lost-items")
def lost_items():
    try:
        search = request.args.get("search", "").strip()

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        base_query = """
        SELECT 
            lost_items.lost_item_id,
            users.full_name AS reported_by,
            item_categories.category_name,
            locations.location_name,
            lost_items.item_name,
            lost_items.item_description,
            lost_items.lost_date,
            lost_items.status,
            img.image_path
        FROM lost_items
        JOIN users ON lost_items.user_id = users.user_id
        JOIN item_categories ON lost_items.category_id = item_categories.category_id
        JOIN locations ON lost_items.location_id = locations.location_id
        LEFT JOIN (
            SELECT lost_item_id, MIN(image_path) AS image_path
            FROM item_images
            WHERE lost_item_id IS NOT NULL
            GROUP BY lost_item_id
        ) img ON img.lost_item_id = lost_items.lost_item_id
        """

        if search:
            query = base_query + """
            WHERE 
                lost_items.item_name LIKE %s
                OR lost_items.item_description LIKE %s
                OR item_categories.category_name LIKE %s
                OR locations.location_name LIKE %s
                OR users.full_name LIKE %s
                OR lost_items.status LIKE %s
            ORDER BY lost_items.lost_item_id DESC
            """

            search_value = "%" + search + "%"

            cursor.execute(query, (
                search_value,
                search_value,
                search_value,
                search_value,
                search_value,
                search_value
            ))
        else:
            query = base_query + """
            ORDER BY lost_items.lost_item_id DESC
            """

            cursor.execute(query)

        items = cursor.fetchall()

        cursor.close()
        connection.close()

        return render_template("lost_items.html", items=items, search=search)

    except Exception as e:
        return f"""
        <h1>Lost Items Search Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/add-lost-item", methods=["GET", "POST"])
def add_lost_item():
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":
            user_id = request.form["user_id"]
            category_id = request.form["category_id"]
            location_id = request.form["location_id"]
            item_name = request.form["item_name"]
            item_description = request.form["item_description"]
            lost_date = request.form["lost_date"]
            status = request.form["status"]

            insert_query = """
            INSERT INTO lost_items
            (user_id, category_id, location_id, item_name, item_description, lost_date, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """

            cursor.execute(
                insert_query,
                (user_id, category_id, location_id, item_name, item_description, lost_date, status)
            )

            lost_item_id = cursor.lastrowid

            item_image = request.files.get("item_image")

            if item_image and item_image.filename != "" and allowed_file(item_image.filename):
                filename = secure_filename(item_image.filename)
                filename = f"lost_{lost_item_id}_{filename}"

                save_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
                item_image.save(save_path)

                db_image_path = f"uploads/{filename}"

                cursor.execute(
                    """
                    INSERT INTO item_images
                    (lost_item_id, image_path)
                    VALUES (%s, %s)
                    """,
                    (lost_item_id, db_image_path)
                )

            connection.commit()

            cursor.close()
            connection.close()
            
            flash("Lost item added successfully ✅", "success")
            return redirect(url_for("lost_items"))

        cursor.execute("SELECT user_id, full_name FROM users WHERE role_id IN (2, 3)")
        users = cursor.fetchall()

        cursor.execute("SELECT category_id, category_name FROM item_categories")
        categories = cursor.fetchall()

        cursor.execute("SELECT location_id, location_name FROM locations")
        locations = cursor.fetchall()

        cursor.close()
        connection.close()

        return render_template(
            "add_lost_item.html",
            users=users,
            categories=categories,
            locations=locations
        )

    except Exception as e:
        return f"""
        <h1>Add Lost Item Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/edit-lost-item/<int:lost_item_id>", methods=["GET", "POST"])
def edit_lost_item(lost_item_id):
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":
            user_id = request.form["user_id"]
            category_id = request.form["category_id"]
            location_id = request.form["location_id"]
            item_name = request.form["item_name"]
            item_description = request.form["item_description"]
            lost_date = request.form["lost_date"]
            status = request.form["status"]

            update_query = """
            UPDATE lost_items
            SET user_id = %s,
                category_id = %s,
                location_id = %s,
                item_name = %s,
                item_description = %s,
                lost_date = %s,
                status = %s
            WHERE lost_item_id = %s
            """

            cursor.execute(
                update_query,
                (user_id, category_id, location_id, item_name, item_description, lost_date, status, lost_item_id)
            )

            connection.commit()

            cursor.close()
            connection.close()

            return redirect(url_for("lost_items"))

        cursor.execute("SELECT * FROM lost_items WHERE lost_item_id = %s", (lost_item_id,))
        item = cursor.fetchone()

        cursor.execute("SELECT user_id, full_name FROM users WHERE role_id IN (2, 3)")
        users = cursor.fetchall()

        cursor.execute("SELECT category_id, category_name FROM item_categories")
        categories = cursor.fetchall()

        cursor.execute("SELECT location_id, location_name FROM locations")
        locations = cursor.fetchall()

        cursor.close()
        connection.close()

        if not item:
            return "Lost item not found"

        return render_template(
            "edit_lost_item.html",
            item=item,
            users=users,
            categories=categories,
            locations=locations
        )

    except Exception as e:
        return f"""
        <h1>Edit Lost Item Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/delete-lost-item/<int:lost_item_id>")
def delete_lost_item(lost_item_id):
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            "DELETE FROM item_images WHERE lost_item_id = %s",
            (lost_item_id,)
        )

        cursor.execute(
            "DELETE FROM lost_items WHERE lost_item_id = %s",
            (lost_item_id,)
        )

        connection.commit()

        cursor.close()
        connection.close()

        return redirect(url_for("lost_items"))

    except Exception as e:
        return f"""
        <h1>Delete Lost Item Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/found-items")
def found_items():
    try:
        search = request.args.get("search", "").strip()

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        base_query = """
        SELECT 
            found_items.found_item_id,
            users.full_name AS found_by,
            item_categories.category_name,
            locations.location_name,
            found_items.item_name,
            found_items.item_description,
            found_items.found_date,
            found_items.handover_status,
            found_items.status,
            img.image_path
        FROM found_items
        JOIN users ON found_items.user_id = users.user_id
        JOIN item_categories ON found_items.category_id = item_categories.category_id
        JOIN locations ON found_items.location_id = locations.location_id
        LEFT JOIN (
            SELECT found_item_id, MIN(image_path) AS image_path
            FROM item_images
            WHERE found_item_id IS NOT NULL
            GROUP BY found_item_id
        ) img ON img.found_item_id = found_items.found_item_id
        """

        if search:
            query = base_query + """
            WHERE 
                found_items.item_name LIKE %s
                OR found_items.item_description LIKE %s
                OR item_categories.category_name LIKE %s
                OR locations.location_name LIKE %s
                OR users.full_name LIKE %s
                OR found_items.handover_status LIKE %s
                OR found_items.status LIKE %s
            ORDER BY found_items.found_item_id DESC
            """

            search_value = "%" + search + "%"

            cursor.execute(query, (
                search_value,
                search_value,
                search_value,
                search_value,
                search_value,
                search_value,
                search_value
            ))

        else:
            query = base_query + """
            ORDER BY found_items.found_item_id DESC
            """

            cursor.execute(query)

        items = cursor.fetchall()

        cursor.close()
        connection.close()

        return render_template("found_items.html", items=items, search=search)

    except Exception as e:
        return f"""
        <h1>Found Items Search Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/add-found-item", methods=["GET", "POST"])
def add_found_item():
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":
            user_id = request.form["user_id"]
            category_id = request.form["category_id"]
            location_id = request.form["location_id"]
            item_name = request.form["item_name"]
            item_description = request.form["item_description"]
            found_date = request.form["found_date"]
            handover_status = request.form["handover_status"]
            status = request.form["status"]

            insert_query = """
            INSERT INTO found_items
            (user_id, category_id, location_id, item_name, item_description, found_date, handover_status, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """

            cursor.execute(
                insert_query,
                (user_id, category_id, location_id, item_name, item_description, found_date, handover_status, status)
            )

            found_item_id = cursor.lastrowid

            item_image = request.files.get("item_image")

            if item_image and item_image.filename != "" and allowed_file(item_image.filename):
                filename = secure_filename(item_image.filename)
                filename = f"found_{found_item_id}_{filename}"

                save_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
                item_image.save(save_path)

                db_image_path = f"uploads/{filename}"

                cursor.execute(
                    """
                    INSERT INTO item_images
                    (found_item_id, image_path)
                    VALUES (%s, %s)
                    """,
                    (found_item_id, db_image_path)
                )

            connection.commit()

            cursor.close()
            connection.close()

            flash("Found item added successfully ✅", "success")
            return redirect(url_for("found_items"))

        cursor.execute("SELECT user_id, full_name FROM users WHERE role_id IN (2, 3)")
        users = cursor.fetchall()

        cursor.execute("SELECT category_id, category_name FROM item_categories")
        categories = cursor.fetchall()

        cursor.execute("SELECT location_id, location_name FROM locations")
        locations = cursor.fetchall()

        cursor.close()
        connection.close()

        return render_template(
            "add_found_item.html",
            users=users,
            categories=categories,
            locations=locations
        )

    except Exception as e:
        return f"""
        <h1>Add Found Item Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/edit-found-item/<int:found_item_id>", methods=["GET", "POST"])
def edit_found_item(found_item_id):
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":
            user_id = request.form["user_id"]
            category_id = request.form["category_id"]
            location_id = request.form["location_id"]
            item_name = request.form["item_name"]
            item_description = request.form["item_description"]
            found_date = request.form["found_date"]
            handover_status = request.form["handover_status"]
            status = request.form["status"]

            update_query = """
            UPDATE found_items
            SET user_id = %s,
                category_id = %s,
                location_id = %s,
                item_name = %s,
                item_description = %s,
                found_date = %s,
                handover_status = %s,
                status = %s
            WHERE found_item_id = %s
            """

            cursor.execute(
                update_query,
                (
                    user_id,
                    category_id,
                    location_id,
                    item_name,
                    item_description,
                    found_date,
                    handover_status,
                    status,
                    found_item_id
                )
            )

            connection.commit()

            cursor.close()
            connection.close()

            return redirect(url_for("found_items"))

        cursor.execute("SELECT * FROM found_items WHERE found_item_id = %s", (found_item_id,))
        item = cursor.fetchone()

        cursor.execute("SELECT user_id, full_name FROM users WHERE role_id IN (2, 3)")
        users = cursor.fetchall()

        cursor.execute("SELECT category_id, category_name FROM item_categories")
        categories = cursor.fetchall()

        cursor.execute("SELECT location_id, location_name FROM locations")
        locations = cursor.fetchall()

        cursor.close()
        connection.close()

        if not item:
            return "Found item not found"

        return render_template(
            "edit_found_item.html",
            item=item,
            users=users,
            categories=categories,
            locations=locations
        )

    except Exception as e:
        return f"""
        <h1>Edit Found Item Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/delete-found-item/<int:found_item_id>")
def delete_found_item(found_item_id):
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            DELETE return_records
            FROM return_records
            JOIN claim_requests 
            ON return_records.claim_id = claim_requests.claim_id
            WHERE claim_requests.found_item_id = %s
        """, (found_item_id,))

        cursor.execute(
            "DELETE FROM claim_requests WHERE found_item_id = %s",
            (found_item_id,)
        )

        cursor.execute(
            "DELETE FROM item_images WHERE found_item_id = %s",
            (found_item_id,)
        )

        cursor.execute(
            "DELETE FROM found_items WHERE found_item_id = %s",
            (found_item_id,)
        )

        connection.commit()

        cursor.close()
        connection.close()

        return redirect(url_for("found_items"))

    except Exception as e:
        return f"""
        <h1>Delete Found Item Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/add-claim", methods=["GET", "POST"])
def add_claim():
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":
            found_item_id = request.form["found_item_id"]
            claimant_user_id = request.form["claimant_user_id"]
            claim_description = request.form["claim_description"]
            proof_details = request.form["proof_details"]
            claim_status = request.form["claim_status"]

            insert_query = """
            INSERT INTO claim_requests
            (found_item_id, claimant_user_id, claim_description, proof_details, claim_status)
            VALUES (%s, %s, %s, %s, %s)
            """

            cursor.execute(
                insert_query,
                (found_item_id, claimant_user_id, claim_description, proof_details, claim_status)
            )

            connection.commit()

            cursor.close()
            connection.close()

            flash("Claim request submitted successfully ✅", "success")
            return redirect(url_for("claims") if session.get("role_name") == "Admin" else url_for("student_dashboard"))

        cursor.execute("""
            SELECT found_item_id, item_name, status
            FROM found_items
            WHERE status IN ('Approved', 'Pending', 'Claimed')
            ORDER BY found_item_id DESC
        """)
        found_items_data = cursor.fetchall()

        if session.get("role_name") == "Admin":
            cursor.execute("""
                SELECT user_id, full_name, registration_no
                FROM users
                WHERE role_id IN (2, 3)
                ORDER BY full_name ASC
            """)
        else:
            cursor.execute("""
                SELECT user_id, full_name, registration_no
                FROM users
                WHERE user_id = %s
            """, (session["user_id"],))

        users = cursor.fetchall()

        cursor.close()
        connection.close()

        return render_template(
            "add_claim.html",
            found_items=found_items_data,
            users=users
        )

    except Exception as e:
        return f"""
        <h1>Add Claim Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/claims")
def claims():
    try:
        search = request.args.get("search", "").strip()

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if search:
            query = """
            SELECT 
                claim_requests.claim_id,
                found_items.item_name,
                found_items.status AS found_status,
                users.full_name AS claimant_name,
                claim_requests.claim_description,
                claim_requests.proof_details,
                claim_requests.claim_status,
                claim_requests.claim_date
            FROM claim_requests
            JOIN found_items ON claim_requests.found_item_id = found_items.found_item_id
            JOIN users ON claim_requests.claimant_user_id = users.user_id
            WHERE
                found_items.item_name LIKE %s
                OR users.full_name LIKE %s
                OR claim_requests.claim_description LIKE %s
                OR claim_requests.proof_details LIKE %s
                OR claim_requests.claim_status LIKE %s
                OR found_items.status LIKE %s
            ORDER BY claim_requests.claim_id DESC
            """

            search_value = "%" + search + "%"

            cursor.execute(query, (
                search_value,
                search_value,
                search_value,
                search_value,
                search_value,
                search_value
            ))

        else:
            query = """
            SELECT 
                claim_requests.claim_id,
                found_items.item_name,
                found_items.status AS found_status,
                users.full_name AS claimant_name,
                claim_requests.claim_description,
                claim_requests.proof_details,
                claim_requests.claim_status,
                claim_requests.claim_date
            FROM claim_requests
            JOIN found_items ON claim_requests.found_item_id = found_items.found_item_id
            JOIN users ON claim_requests.claimant_user_id = users.user_id
            ORDER BY claim_requests.claim_id DESC
            """

            cursor.execute(query)

        claims_data = cursor.fetchall()

        cursor.close()
        connection.close()

        return render_template("claims.html", claims=claims_data, search=search)

    except Exception as e:
        return f"""
        <h1>Claims Search Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/update-claim-status/<int:claim_id>/<new_status>")
def update_claim_status(claim_id, new_status):
    try:
        if new_status not in ["Approved", "Rejected"]:
            return "Invalid status"

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT 
                claim_requests.found_item_id,
                claim_requests.claimant_user_id,
                found_items.item_name
            FROM claim_requests
            JOIN found_items ON claim_requests.found_item_id = found_items.found_item_id
            WHERE claim_requests.claim_id = %s
        """, (claim_id,))

        claim = cursor.fetchone()

        if not claim:
            cursor.close()
            connection.close()
            return "Claim not found"

        found_item_id = claim["found_item_id"]
        claimant_user_id = claim["claimant_user_id"]
        item_name = claim["item_name"]

        cursor.execute(
            "UPDATE claim_requests SET claim_status = %s WHERE claim_id = %s",
            (new_status, claim_id)
        )

        if new_status == "Approved":
            cursor.execute(
                "UPDATE found_items SET status = 'Claimed' WHERE found_item_id = %s",
                (found_item_id,)
            )

            cursor.execute("""
                UPDATE claim_requests
                SET claim_status = 'Rejected'
                WHERE found_item_id = %s 
                AND claim_id != %s 
                AND claim_status = 'Pending'
            """, (found_item_id, claim_id))

            notification_title = "Claim Approved"
            notification_message = f"Your claim for '{item_name}' has been approved."
        else:
            notification_title = "Claim Rejected"
            notification_message = f"Your claim for '{item_name}' has been rejected."

        cursor.execute("""
            INSERT INTO notifications
            (user_id, title, message)
            VALUES (%s, %s, %s)
        """, (claimant_user_id, notification_title, notification_message))

        connection.commit()

        cursor.close()
        connection.close()

        return redirect(url_for("claims"))

    except Exception as e:
        return f"""
        <h1>Update Claim Status Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/mark-returned/<int:claim_id>")
def mark_returned(claim_id):
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT 
                claim_requests.claim_id,
                claim_requests.found_item_id,
                claim_requests.claimant_user_id,
                claim_requests.claim_status,
                found_items.status AS found_status,
                found_items.item_name
            FROM claim_requests
            JOIN found_items ON claim_requests.found_item_id = found_items.found_item_id
            WHERE claim_requests.claim_id = %s
        """, (claim_id,))

        claim = cursor.fetchone()

        if not claim:
            cursor.close()
            connection.close()
            return "Claim not found"

        if claim["claim_status"] != "Approved":
            cursor.close()
            connection.close()
            return "Only approved claims can be marked as returned"

        if claim["found_status"] == "Returned":
            cursor.close()
            connection.close()
            return redirect(url_for("claims"))

        cursor.execute(
            "SELECT return_id FROM return_records WHERE claim_id = %s",
            (claim_id,)
        )

        existing_return = cursor.fetchone()

        if not existing_return:
            cursor.execute("""
                INSERT INTO return_records
                (claim_id, admin_id, returned_to_user_id, remarks)
                VALUES (%s, %s, %s, %s)
            """, (
                claim_id,
                session.get("user_id", 1),
                claim["claimant_user_id"],
                "Item returned to the approved claimant"
            ))

        cursor.execute(
            "UPDATE found_items SET status = 'Returned' WHERE found_item_id = %s",
            (claim["found_item_id"],)
        )

        cursor.execute("""
            INSERT INTO notifications
            (user_id, title, message)
            VALUES (%s, %s, %s)
        """, (
            claim["claimant_user_id"],
            "Item Returned",
            f"Your claimed item '{claim['item_name']}' has been marked as returned."
        ))

        connection.commit()

        cursor.close()
        connection.close()

        return redirect(url_for("claims"))

    except Exception as e:
        return f"""
        <h1>Mark Returned Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/return-records")
def return_records():
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        query = """
        SELECT 
            return_records.return_id,
            claim_requests.claim_id,
            found_items.item_name,
            admin.full_name AS admin_name,
            returned_user.full_name AS returned_to,
            return_records.return_date,
            return_records.remarks
        FROM return_records
        JOIN claim_requests ON return_records.claim_id = claim_requests.claim_id
        JOIN found_items ON claim_requests.found_item_id = found_items.found_item_id
        JOIN users AS admin ON return_records.admin_id = admin.user_id
        JOIN users AS returned_user ON return_records.returned_to_user_id = returned_user.user_id
        ORDER BY return_records.return_id DESC
        """

        cursor.execute(query)
        records = cursor.fetchall()

        cursor.close()
        connection.close()

        return render_template("return_records.html", records=records)

    except Exception as e:
        return f"""
        <h1>Return Records Page Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/reports")
def reports():
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("SELECT COUNT(*) AS total FROM users")
        total_users = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM lost_items")
        total_lost_items = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM found_items")
        total_found_items = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM claim_requests WHERE claim_status = 'Pending'")
        pending_claims = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM claim_requests WHERE claim_status = 'Approved'")
        approved_claims = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM return_records")
        returned_items = cursor.fetchone()["total"]

        cursor.execute("""
            SELECT status, COUNT(*) AS total
            FROM lost_items
            GROUP BY status
        """)
        lost_status_report = cursor.fetchall()

        cursor.execute("""
            SELECT status, COUNT(*) AS total
            FROM found_items
            GROUP BY status
        """)
        found_status_report = cursor.fetchall()

        cursor.close()
        connection.close()

        stats = {
            "total_users": total_users,
            "total_lost_items": total_lost_items,
            "total_found_items": total_found_items,
            "pending_claims": pending_claims,
            "approved_claims": approved_claims,
            "returned_items": returned_items
        }

        return render_template(
            "reports.html",
            stats=stats,
            lost_status_report=lost_status_report,
            found_status_report=found_status_report
        )

    except Exception as e:
        return f"""
        <h1>Reports Page Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/notifications")
def notifications():
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        query = """
        SELECT 
            notifications.notification_id,
            users.full_name,
            notifications.title,
            notifications.message,
            notifications.is_read,
            notifications.created_at
        FROM notifications
        JOIN users ON notifications.user_id = users.user_id
        ORDER BY notifications.notification_id DESC
        """

        cursor.execute(query)
        notifications_data = cursor.fetchall()

        cursor.close()
        connection.close()

        return render_template("notifications.html", notifications=notifications_data)

    except Exception as e:
        return f"""
        <h1>Notifications Page Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/mark-notification-read/<int:notification_id>")
def mark_notification_read(notification_id):
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            "UPDATE notifications SET is_read = TRUE WHERE notification_id = %s",
            (notification_id,)
        )

        connection.commit()

        cursor.close()
        connection.close()

        return redirect(url_for("notifications"))

    except Exception as e:
        return f"""
        <h1>Mark Notification Read Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/mark-all-notifications-read")
def mark_all_notifications_read():
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("UPDATE notifications SET is_read = TRUE")

        connection.commit()

        cursor.close()
        connection.close()

        return redirect(url_for("notifications"))

    except Exception as e:
        return f"""
        <h1>Mark All Notifications Read Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/categories", methods=["GET", "POST"])
def categories():
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":
            category_name = request.form["category_name"]
            description = request.form["description"]

            cursor.execute("""
                INSERT IGNORE INTO item_categories
                (category_name, description)
                VALUES (%s, %s)
            """, (category_name, description))

            connection.commit()

            cursor.close()
            connection.close()

            flash("Category saved successfully ✅", "success")
            return redirect(url_for("categories"))

        cursor.execute("""
            SELECT 
                category_id,
                category_name,
                description,
                created_at
            FROM item_categories
            ORDER BY category_id DESC
        """)

        categories_data = cursor.fetchall()

        cursor.close()
        connection.close()

        return render_template("categories.html", categories=categories_data)

    except Exception as e:
        return f"""
        <h1>Categories Page Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/edit-category/<int:category_id>", methods=["GET", "POST"])
def edit_category(category_id):
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":
            category_name = request.form["category_name"]
            description = request.form["description"]

            cursor.execute("""
                UPDATE item_categories
                SET category_name = %s,
                    description = %s
                WHERE category_id = %s
            """, (category_name, description, category_id))

            connection.commit()

            cursor.close()
            connection.close()

            return redirect(url_for("categories"))

        cursor.execute(
            "SELECT * FROM item_categories WHERE category_id = %s",
            (category_id,)
        )
        category = cursor.fetchone()

        cursor.close()
        connection.close()

        if not category:
            return "Category not found"

        return render_template("edit_category.html", category=category)

    except Exception as e:
        return f"""
        <h1>Edit Category Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/delete-category/<int:category_id>")
def delete_category(category_id):
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                (SELECT COUNT(*) FROM lost_items WHERE category_id = %s) AS lost_count,
                (SELECT COUNT(*) FROM found_items WHERE category_id = %s) AS found_count
        """, (category_id, category_id))

        usage = cursor.fetchone()

        if usage["lost_count"] > 0 or usage["found_count"] > 0:
            cursor.close()
            connection.close()

            return """
            <h1>Category Cannot Be Deleted ❌</h1>
            <p>This category is already used in lost or found item records.</p>
            <a href="/categories">Go Back to Categories</a>
            """

        cursor.execute(
            "DELETE FROM item_categories WHERE category_id = %s",
            (category_id,)
        )

        connection.commit()

        cursor.close()
        connection.close()

        return redirect(url_for("categories"))

    except Exception as e:
        return f"""
        <h1>Delete Category Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/locations", methods=["GET", "POST"])
def locations():
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":
            location_name = request.form["location_name"]
            description = request.form["description"]

            cursor.execute("""
                INSERT IGNORE INTO locations
                (location_name, description)
                VALUES (%s, %s)
            """, (location_name, description))

            connection.commit()

            cursor.close()
            connection.close()

            flash("Location saved successfully ✅", "success")
            return redirect(url_for("locations"))

        cursor.execute("""
            SELECT 
                location_id,
                location_name,
                description,
                created_at
            FROM locations
            ORDER BY location_id DESC
        """)

        locations_data = cursor.fetchall()

        cursor.close()
        connection.close()

        return render_template("locations.html", locations=locations_data)

    except Exception as e:
        return f"""
        <h1>Locations Page Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/edit-location/<int:location_id>", methods=["GET", "POST"])
def edit_location(location_id):
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":
            location_name = request.form["location_name"]
            description = request.form["description"]

            cursor.execute("""
                UPDATE locations
                SET location_name = %s,
                    description = %s
                WHERE location_id = %s
            """, (location_name, description, location_id))

            connection.commit()

            cursor.close()
            connection.close()

            return redirect(url_for("locations"))

        cursor.execute(
            "SELECT * FROM locations WHERE location_id = %s",
            (location_id,)
        )
        location = cursor.fetchone()

        cursor.close()
        connection.close()

        if not location:
            return "Location not found"

        return render_template("edit_location.html", location=location)

    except Exception as e:
        return f"""
        <h1>Edit Location Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/delete-location/<int:location_id>")
def delete_location(location_id):
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                (SELECT COUNT(*) FROM lost_items WHERE location_id = %s) AS lost_count,
                (SELECT COUNT(*) FROM found_items WHERE location_id = %s) AS found_count
        """, (location_id, location_id))

        usage = cursor.fetchone()

        if usage["lost_count"] > 0 or usage["found_count"] > 0:
            cursor.close()
            connection.close()

            return """
            <h1>Location Cannot Be Deleted ❌</h1>
            <p>This location is already used in lost or found item records.</p>
            <a href="/locations">Go Back to Locations</a>
            """

        cursor.execute(
            "DELETE FROM locations WHERE location_id = %s",
            (location_id,)
        )

        connection.commit()

        cursor.close()
        connection.close()

        return redirect(url_for("locations"))

    except Exception as e:
        return f"""
        <h1>Delete Location Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/add-user", methods=["GET", "POST"])
def add_user():
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":
            role_id = request.form["role_id"]
            full_name = request.form["full_name"]
            email = request.form["email"]
            phone = request.form["phone"]
            registration_no = request.form["registration_no"]
            department = request.form["department"]
            password = request.form["password"]
            status = request.form["status"]

            insert_query = """
            INSERT INTO users
            (role_id, full_name, email, phone, registration_no, department, password, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """

            cursor.execute(
                insert_query,
                (role_id, full_name, email, phone, registration_no, department, password, status)
            )

            connection.commit()

            cursor.close()
            connection.close()

            flash("User added successfully ✅", "success")
            return redirect(url_for("users"))

        cursor.execute("SELECT role_id, role_name FROM roles")
        roles = cursor.fetchall()

        cursor.close()
        connection.close()

        return render_template("add_user.html", roles=roles)

    except Exception as e:
        return f"""
        <h1>Add User Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/edit-user/<int:user_id>", methods=["GET", "POST"])
def edit_user(user_id):
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":
            role_id = request.form["role_id"]
            full_name = request.form["full_name"]
            email = request.form["email"]
            phone = request.form["phone"]
            registration_no = request.form["registration_no"]
            department = request.form["department"]
            password = request.form["password"]
            status = request.form["status"]

            update_query = """
            UPDATE users
            SET role_id = %s,
                full_name = %s,
                email = %s,
                phone = %s,
                registration_no = %s,
                department = %s,
                password = %s,
                status = %s
            WHERE user_id = %s
            """

            cursor.execute(
                update_query,
                (
                    role_id,
                    full_name,
                    email,
                    phone,
                    registration_no,
                    department,
                    password,
                    status,
                    user_id
                )
            )

            connection.commit()

            cursor.close()
            connection.close()

            return redirect(url_for("users"))

        cursor.execute("SELECT * FROM users WHERE user_id = %s", (user_id,))
        user = cursor.fetchone()

        cursor.execute("SELECT role_id, role_name FROM roles")
        roles = cursor.fetchall()

        cursor.close()
        connection.close()

        if not user:
            return "User not found"

        return render_template("edit_user.html", user=user, roles=roles)

    except Exception as e:
        return f"""
        <h1>Edit User Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/deactivate-user/<int:user_id>")
def deactivate_user(user_id):
    try:
        if user_id == session.get("user_id"):
            return "You cannot deactivate your own account"

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            "UPDATE users SET status = 'Inactive' WHERE user_id = %s",
            (user_id,)
        )

        connection.commit()

        cursor.close()
        connection.close()

        return redirect(url_for("users"))

    except Exception as e:
        return f"""
        <h1>Deactivate User Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/activate-user/<int:user_id>")
def activate_user(user_id):
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            "UPDATE users SET status = 'Active' WHERE user_id = %s",
            (user_id,)
        )

        connection.commit()

        cursor.close()
        connection.close()

        return redirect(url_for("users"))

    except Exception as e:
        return f"""
        <h1>Activate User Error ❌</h1>
        <p>{str(e)}</p>
        """


@app.route("/users")
def users():
    try:
        search = request.args.get("search", "").strip()

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if search:
            query = """
            SELECT 
                users.user_id,
                roles.role_name,
                users.full_name,
                users.email,
                users.phone,
                users.registration_no,
                users.department,
                users.status,
                users.created_at
            FROM users
            JOIN roles ON users.role_id = roles.role_id
            WHERE
                users.full_name LIKE %s
                OR users.email LIKE %s
                OR users.phone LIKE %s
                OR users.registration_no LIKE %s
                OR users.department LIKE %s
                OR users.status LIKE %s
                OR roles.role_name LIKE %s
            ORDER BY users.user_id DESC
            """

            search_value = "%" + search + "%"

            cursor.execute(query, (
                search_value,
                search_value,
                search_value,
                search_value,
                search_value,
                search_value,
                search_value
            ))

        else:
            query = """
            SELECT 
                users.user_id,
                roles.role_name,
                users.full_name,
                users.email,
                users.phone,
                users.registration_no,
                users.department,
                users.status,
                users.created_at
            FROM users
            JOIN roles ON users.role_id = roles.role_id
            ORDER BY users.user_id DESC
            """

            cursor.execute(query)

        users_data = cursor.fetchall()

        cursor.close()
        connection.close()

        return render_template("users.html", users=users_data, search=search)

    except Exception as e:
        return f"""
        <h1>Users Search Error ❌</h1>
        <p>{str(e)}</p>
        """


if __name__ == "__main__":
    app.run(debug=True)