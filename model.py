from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

class User(db.Model):
    __tablename__ = 'users'
    userid = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), nullable=False, unique=True)
    password = db.Column(db.String(200), nullable=False)  # Hashed password
    lab_tech = db.Column(db.Boolean, nullable=False, default=False)  # True if lab technician

class Equipment(db.Model):
    __tablename__ = 'equipment'
    equipment_id = db.Column(db.String(20), primary_key=True)
    equipment_name = db.Column(db.String(80), unique=True, nullable=False)
    quantity = db.Column(db.Integer, nullable=False)

class Request(db.Model):
    __tablename__ = 'requests'
    request_id = db.Column(db.Integer, primary_key=True)
    userid = db.Column(db.Integer, db.ForeignKey('users.userid'), nullable=False)
    equipment_id = db.Column(db.String(20), db.ForeignKey('equipment.equipment_id'), nullable=False)
    request_quantity = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(10), nullable=False, default="Pending")  # Pending, Approved, Denied
    comment = db.Column(db.String(255), nullable=True)
    title = db.Column(db.String(255), nullable=True)  # Title of the request (added)
    username = db.Column(db.String(80), nullable=False)  # Username of the requester (added)
    equipment_name = db.Column(db.String(80), nullable=False)  # Name of the equipment (added)

    user = db.relationship('User', backref='requests')
    equipment = db.relationship('Equipment', backref='requests')
