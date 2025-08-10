import os
from datetime import timedelta
from flask import Flask, render_template, request, redirect, url_for, session, flash
from model import db, User, Equipment, Request
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
basedir = os.path.abspath(os.path.dirname(__file__))

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'lab_equipment.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = 'your_secret_key_here'  # REPLACE with a strong secret key!

# Session timeout after 15 minutes inactivity
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(minutes=15)

db.init_app(app)

# Initialize database and sample data if empty
with app.app_context():
    db.create_all()
    if not User.query.first():
        user1 = User(username='tech_mrjoshi', password=generate_password_hash('techpass'), lab_tech=True)
        user2 = User(username='student_anna', password=generate_password_hash('studentpass'), lab_tech=False)
        user3 = User(username='student_bob', password=generate_password_hash('studentpass'), lab_tech=False)
        db.session.add_all([user1, user2, user3])

        eq1 = Equipment(equipment_id='EQP01', equipment_name='Microscope', quantity=5)
        eq2 = Equipment(equipment_id='EQP02', equipment_name='Beaker Set', quantity=20)
        eq3 = Equipment(equipment_id='EQP03', equipment_name='Test Tube Rack', quantity=15)
        db.session.add_all([eq1, eq2, eq3])
        db.session.commit()


# ------------------ Routes --------------------


@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            session['userid'] = user.userid
            session['username'] = user.username
            session['lab_tech'] = user.lab_tech
            session.permanent = True  # enable session timeout on inactivity
            flash(f"Welcome, {user.username}!", "success")
            if user.lab_tech:
                return redirect(url_for('technician_home'))
            else:
                return redirect(url_for('student_home'))
        else:
            flash('Invalid username or password', 'error')
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully', 'info')
    return redirect(url_for('login'))


# ---------- STUDENT ROUTES ----------


@app.route('/student')
def student_home():
    if 'userid' not in session or session.get('lab_tech'):
        return redirect(url_for('login'))
    userid = session['userid']
    from collections import defaultdict
    equipment_list = Equipment.query.order_by(Equipment.equipment_name.asc()).all()
    grouped_equipment = defaultdict(list)
    for eq in equipment_list:
        letter = eq.equipment_name[0].upper()
        grouped_equipment[letter].append(eq)
    reqs = Request.query.filter(Request.userid == userid).order_by(Request.request_id.desc()).all()
    return render_template('student_home.html', grouped_equipment=dict(sorted(grouped_equipment.items())), requests=reqs)


@app.route('/student/request', methods=['POST'])
def make_request():
    import json
    if 'userid' not in session or session.get('lab_tech'):
        return redirect(url_for('login'))
    userid = session['userid']
    title = request.form.get('title', '').strip()
    equipment_data_json = request.form.get('selected_equipment_data')
    if not title or not equipment_data_json or equipment_data_json == '{}':
        flash('Please provide a title and select at least one equipment.', 'error')
        return redirect(url_for('student_home'))
    existing_req = Request.query.filter_by(userid=userid, status='Pending').first()
    if existing_req:
        flash('You already have a pending request.', 'error')
        return redirect(url_for('student_home'))
    errors = []
    try:
        equipment_data = json.loads(equipment_data_json)
    except Exception:
        flash('Could not read equipment selection.', 'error')
        return redirect(url_for('student_home'))
    for eqid, entry in equipment_data.items():
        try:
            qty = int(entry['qty'])
        except ValueError:
            errors.append(f"Invalid quantity for {entry.get('name', 'equipment')}.")
            continue
        equipment = Equipment.query.filter_by(equipment_id=eqid).first()
        if not equipment:
            errors.append(f"{entry.get('name', 'Equipment')} not found.")
            continue
        if qty > equipment.quantity:
            errors.append(f"Only {equipment.quantity} units of {entry.get('name', 'equipment')} available.")
            continue
        new_req = Request(
            title=title,
            userid=userid,
            username=session['username'],
            equipment_id=eqid,
            equipment_name=entry['name'],
            request_quantity=qty,
            status='Pending'
        )
        db.session.add(new_req)
    if errors:
        db.session.rollback()
        flash(' '.join(errors), 'error')
    else:
        db.session.commit()
        flash('Your equipment request has been submitted.', 'success')
    return redirect(url_for('student_home'))


@app.route('/student/request/remove/<int:request_id>', methods=['POST'])
def remove_request(request_id):
    if 'userid' not in session or session.get('lab_tech'):
        return redirect(url_for('login'))
    req = Request.query.get_or_404(request_id)
    if req.userid != session['userid']:
        flash("You can only remove your own requests.", "error")
        return redirect(url_for('student_home'))
    if req.status.lower() not in ['approved', 'denied']:
        flash("You can only remove requests that have been approved or denied.", "error")
        return redirect(url_for('student_home'))
    try:
        db.session.delete(req)
        db.session.commit()
        flash("Request removed!", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error removing request: {str(e)}", "error")
    return redirect(url_for('student_home'))


# ---------- TECHNICIAN ROUTES ----------


@app.route('/technician')
def technician_home():
    if 'userid' not in session or not session.get('lab_tech'):
        return redirect(url_for('login'))
    pending_requests = Request.query.filter_by(status='Pending').all()
    return render_template('technician_home.html', requests=pending_requests)


@app.route('/technician/requests')
def technician_requests():
    if 'userid' not in session or not session.get('lab_tech'):
        return redirect(url_for('login'))
    all_requests = Request.query.order_by(Request.request_id.desc()).all()
    return render_template('technician_requests.html', requests=all_requests)


@app.route('/technician/request/<int:request_id>/action', methods=['POST'])
def technician_action(request_id):
    if 'userid' not in session or not session.get('lab_tech'):
        return redirect(url_for('login'))
    req = Request.query.get_or_404(request_id)
    if req.status.lower() != 'pending':
        flash("This request has already been processed.", "error")
        return redirect(url_for('technician_home'))

    action = request.form.get('action', '').lower()
    comment = request.form.get('comment', '').strip()

    if action == 'approve':
        equipment = Equipment.query.filter_by(equipment_id=req.equipment_id).first()
        if equipment and equipment.quantity >= req.request_quantity:
            equipment.quantity -= req.request_quantity
            req.status = 'Approved'
            req.comment = comment
            try:
                db.session.commit()
                flash("Request approved and inventory updated.", 'success')
            except Exception as e:
                db.session.rollback()
                flash(f"Error updating database: {str(e)}", 'error')
        else:
            flash("Not enough equipment in inventory to approve this request.", 'error')
            return redirect(url_for('technician_home'))

    elif action == 'deny':
        req.status = 'Denied'
        req.comment = comment
        try:
            db.session.commit()
            flash("Request denied.", 'info')
        except Exception as e:
            db.session.rollback()
            flash(f"Error updating database: {str(e)}", 'error')
    else:
        flash("Invalid action.", 'error')
        return redirect(url_for('technician_home'))

    return redirect(url_for('technician_home'))


# Inventory routes


@app.route('/technician/inventory')
def view_inventory():
    if 'userid' not in session or not session.get('lab_tech'):
        return redirect(url_for('login'))
    from collections import defaultdict
    equipment_list = Equipment.query.order_by(Equipment.equipment_name.asc()).all()
    grouped_equipment = defaultdict(list)
    for eq in equipment_list:
        letter = eq.equipment_name[0].upper()
        grouped_equipment[letter].append(eq)
    grouped_equipment = dict(sorted(grouped_equipment.items()))
    return render_template('inventory.html', grouped_equipment=grouped_equipment)


@app.route('/technician/inventory/edit/<equipment_id>', methods=['GET', 'POST'])
def edit_equipment(equipment_id):
    if 'userid' not in session or not session.get('lab_tech'):
        return redirect(url_for('login'))
    equipment = Equipment.query.get_or_404(equipment_id)
    if request.method == 'POST':
        equipment.equipment_name = request.form['equipment_name']
        try:
            quantity = int(request.form['quantity'])
            if quantity < 0:
                flash('Quantity cannot be negative.', 'error')
                return render_template('edit_equipment.html', equipment=equipment)
            equipment.quantity = quantity
        except ValueError:
            flash('Quantity must be an integer.', 'error')
            return render_template('edit_equipment.html', equipment=equipment)
        try:
            db.session.commit()
            flash('Equipment updated successfully.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f"Error updating equipment: {str(e)}", 'error')
        return redirect(url_for('view_inventory'))
    return render_template('edit_equipment.html', equipment=equipment)


@app.route('/technician/inventory/add', methods=['GET', 'POST'])
def add_equipment():
    if 'userid' not in session or not session.get('lab_tech'):
        return redirect(url_for('login'))
    if request.method == 'POST':
        equipment_id = request.form['equipment_id'].strip()
        equipment_name = request.form['equipment_name'].strip()
        try:
            quantity = int(request.form['quantity'])
            if quantity < 0:
                flash("Quantity cannot be negative.", "error")
                return render_template('add_equipment.html')
        except ValueError:
            flash("Quantity must be an integer.", "error")
            return render_template('add_equipment.html')

        existing_eq = Equipment.query.filter(
            (Equipment.equipment_id == equipment_id) | (Equipment.equipment_name == equipment_name)
        ).first()
        if existing_eq:
            flash("Equipment ID or name already exists.", "error")
            return render_template('add_equipment.html')

        new_eq = Equipment(equipment_id=equipment_id, equipment_name=equipment_name, quantity=quantity)
        try:
            db.session.add(new_eq)
            db.session.commit()
            flash("New equipment added!", "success")
            return redirect(url_for('view_inventory'))
        except Exception as e:
            db.session.rollback()
            flash(f"Failed to add equipment: {str(e)}", "error")
            return render_template('add_equipment.html')
    return render_template('add_equipment.html')


from werkzeug.security import generate_password_hash


@app.route('/technician/add_student', methods=['GET', 'POST'])
def add_student():
    if 'userid' not in session or not session.get('lab_tech'):
        return redirect(url_for('login'))

    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        confirm_password = request.form['confirm_password']

        # Basic validations
        if not username or not password or not confirm_password:
            flash("All fields are required.", "error")
            return render_template('add_student.html')

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template('add_student.html')

        # Check duplicate username
        existing_user = User.query.filter_by(username=username).first()
        if existing_user:
            flash("Username already exists. Please choose another.", "error")
            return render_template('add_student.html')

        # Create student user
        hashed_password = generate_password_hash(password)
        new_student = User(username=username, password=hashed_password, lab_tech=False)
        try:
            db.session.add(new_student)
            db.session.commit()
            flash(f"Student '{username}' added successfully!", "success")
            return redirect(url_for('technician_home'))
        except Exception as e:
            db.session.rollback()
            flash(f"Error adding student: {str(e)}", "error")
            return render_template('add_student.html')

    # GET request just renders the form
    return render_template('add_student.html')


if __name__ == '__main__':
    app.run(debug=True, port=8000)
