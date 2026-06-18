from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, date
import pymysql
import os
pymysql.install_as_MySQLdb()

app = Flask(__name__)
CORS(app)

# ✅ Reads from Railway environment variable
db_url = os.environ.get('DATABASE_URL', '')
app.config['SQLALCHEMY_DATABASE_URI'] = db_url
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = 'saferoute_secret'

db = SQLAlchemy(app)


# ─────────────────────────────────────────
# MODELS
# ─────────────────────────────────────────

class User(db.Model):
    __tablename__ = 'users'
    id         = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name       = db.Column(db.String(255), nullable=False)
    email      = db.Column(db.String(255), unique=True, nullable=False)
    phone      = db.Column(db.String(50),  nullable=False)
    password   = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class ActiveSession(db.Model):
    __tablename__ = 'active_sessions'
    id       = db.Column(db.Integer, primary_key=True, autoincrement=True)
    email    = db.Column(db.String(255), nullable=False)
    login_at = db.Column(db.DateTime, default=datetime.utcnow)

class Contact(db.Model):
    __tablename__ = 'contacts'
    id         = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id    = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    name       = db.Column(db.String(255), nullable=False)
    phone      = db.Column(db.String(50),  nullable=False)
    relation   = db.Column(db.String(100), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Report(db.Model):
    __tablename__ = 'reports'
    id         = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id    = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    type       = db.Column(db.String(60),  nullable=False)
    area       = db.Column(db.String(255), nullable=True)
    note       = db.Column(db.String(500), nullable=True)
    icon       = db.Column(db.String(50),  nullable=True)
    color      = db.Column(db.String(20),  nullable=True)
    lat        = db.Column(db.Float, nullable=False)
    lng        = db.Column(db.Float, nullable=False)
    anonymous  = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class SosEvent(db.Model):
    __tablename__ = 'sos_events'
    id         = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id    = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    lat        = db.Column(db.Float, nullable=False)
    lng        = db.Column(db.Float, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# ─────────────────────────────────────────
# AUTH
# ─────────────────────────────────────────

@app.route('/signup', methods=['POST'])
def signup():
    try:
        data = request.get_json()
        required = ['name', 'email', 'phone', 'password', 'confirm_password']
        if not data or not all(k in data for k in required):
            return jsonify({'error': 'Missing required fields'}), 400
        if data['password'] != data['confirm_password']:
            return jsonify({'error': 'Passwords do not match'}), 400
        if User.query.filter_by(email=data['email']).first():
            return jsonify({'error': 'Email already registered'}), 409
        new_user = User(
            name=data['name'], email=data['email'], phone=data['phone'],
            password=generate_password_hash(data['password'])
        )
        db.session.add(new_user)
        db.session.commit()
        return jsonify({'message': 'User registered successfully'}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Server error: {str(e)}'}), 500

@app.route('/login', methods=['POST'])
def login():
    try:
        data = request.get_json()
        if not data or 'email' not in data or 'password' not in data:
            return jsonify({'error': 'Email and password required'}), 400
        user = User.query.filter_by(email=data['email']).first()
        if not user or not check_password_hash(user.password, data['password']):
            return jsonify({'error': 'Invalid credentials'}), 401
        session = ActiveSession(email=user.email)
        db.session.add(session)
        db.session.commit()
        return jsonify({'message': 'Login successful', 'user': {
            'id': user.id, 'name': user.name, 'email': user.email,
            'phone': user.phone
        }}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Server error: {str(e)}'}), 500

@app.route('/get_current_user', methods=['GET'])
def get_current_user():
    try:
        last = ActiveSession.query.order_by(ActiveSession.id.desc()).first()
        if not last:
            return jsonify({'error': 'No active user found'}), 404
        user = User.query.filter_by(email=last.email).first()
        if not user:
            return jsonify({'error': 'User not found'}), 404
        return jsonify({
            'id': user.id, 'name': user.name, 'email': user.email,
            'phone': user.phone
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/profile/<int:user_id>', methods=['PUT'])
def update_profile(user_id):
    try:
        data = request.get_json()
        user = User.query.get(user_id)
        if not user:
            return jsonify({'error': 'User not found'}), 404
        user.name  = data.get('name',  user.name)
        user.phone = data.get('phone', user.phone)
        db.session.commit()
        return jsonify({'message': 'Profile updated', 'user': {
            'id': user.id, 'name': user.name, 'email': user.email,
            'phone': user.phone
        }}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


# ─────────────────────────────────────────
# EMERGENCY CONTACTS
# ─────────────────────────────────────────

@app.route('/contacts/<int:user_id>', methods=['GET'])
def get_contacts(user_id):
    try:
        rows = Contact.query.filter_by(user_id=user_id)\
            .order_by(Contact.created_at.asc()).all()
        return jsonify([{
            'id': c.id, 'name': c.name, 'phone': c.phone,
            'relation': c.relation or ''
        } for c in rows]), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/contacts', methods=['POST'])
def add_contact():
    try:
        data     = request.get_json()
        required = ['user_id', 'name', 'phone']
        if not data or not all(k in data for k in required):
            return jsonify({'error': 'Missing required fields'}), 400
        c = Contact(
            user_id=data['user_id'], name=data['name'],
            phone=data['phone'], relation=data.get('relation', '')
        )
        db.session.add(c)
        db.session.commit()
        return jsonify({'message': 'Contact added', 'id': c.id}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/contacts/<int:contact_id>', methods=['PUT'])
def update_contact(contact_id):
    try:
        data = request.get_json()
        c = Contact.query.get(contact_id)
        if not c:
            return jsonify({'error': 'Contact not found'}), 404
        c.name     = data.get('name',     c.name)
        c.phone    = data.get('phone',    c.phone)
        c.relation = data.get('relation', c.relation)
        db.session.commit()
        return jsonify({'message': 'Contact updated'}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/contacts/<int:contact_id>', methods=['DELETE'])
def delete_contact(contact_id):
    try:
        c = Contact.query.get(contact_id)
        if not c:
            return jsonify({'error': 'Contact not found'}), 404
        db.session.delete(c)
        db.session.commit()
        return jsonify({'message': 'Contact deleted'}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


# ─────────────────────────────────────────
# INCIDENT REPORTS
# ─────────────────────────────────────────

@app.route('/reports', methods=['GET'])
def get_reports():
    try:
        rows = Report.query.order_by(Report.created_at.desc()).limit(100).all()
        return jsonify([{
            'id': r.id, 'type': r.type, 'area': r.area or '',
            'note': r.note or '', 'icon': r.icon, 'color': r.color,
            'lat': r.lat, 'lng': r.lng, 'anonymous': r.anonymous,
            'created_at': r.created_at.isoformat() + 'Z'
        } for r in rows]), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/reports', methods=['POST'])
def add_report():
    try:
        data     = request.get_json()
        required = ['type', 'lat', 'lng']
        if not data or not all(k in data for k in required):
            return jsonify({'error': 'Missing required fields'}), 400
        r = Report(
            user_id=data.get('user_id'),
            type=data['type'], area=data.get('area', ''),
            note=data.get('note', ''),
            icon=data.get('icon', ''), color=data.get('color', ''),
            lat=float(data['lat']), lng=float(data['lng']),
            anonymous=bool(data.get('anonymous', True))
        )
        db.session.add(r)
        db.session.commit()
        return jsonify({'message': 'Report submitted', 'id': r.id}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


# ─────────────────────────────────────────
# DANGER ZONES  (computed from reports via grid clustering)
# ─────────────────────────────────────────

@app.route('/danger_zones', methods=['GET'])
def danger_zones():
    try:
        cell = 0.003  # ~330 m grid
        grid = {}
        for r in Report.query.all():
            key = (round(r.lat / cell), round(r.lng / cell))
            grid.setdefault(key, []).append(r)
        zones = []
        for rs in grid.values():
            n   = len(rs)
            lat = sum(x.lat for x in rs) / n
            lng = sum(x.lng for x in rs) / n
            radius = min(150 + n * 70, 400)
            reason = f"{n} incident{'s' if n > 1 else ''} reported here"
            zones.append({'lat': lat, 'lng': lng,
                          'radius': radius, 'reason': reason})
        return jsonify(zones), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ─────────────────────────────────────────
# SOS
# ─────────────────────────────────────────

@app.route('/sos', methods=['POST'])
def sos():
    try:
        data = request.get_json()
        if not data or 'lat' not in data or 'lng' not in data:
            return jsonify({'error': 'lat and lng required'}), 400
        ev = SosEvent(user_id=data.get('user_id'),
                      lat=float(data['lat']), lng=float(data['lng']))
        db.session.add(ev)
        db.session.commit()
        return jsonify({'message': 'SOS logged'}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


# ─────────────────────────────────────────
# HOME DASHBOARD (aggregate endpoint)
# ─────────────────────────────────────────

@app.route('/dashboard/<int:user_id>', methods=['GET'])
def get_dashboard(user_id):
    """Single endpoint a home/summary screen can call."""
    try:
        contacts_count = Contact.query.filter_by(user_id=user_id).count()
        reports_total  = Report.query.count()
        recent = Report.query.order_by(Report.created_at.desc()).limit(5).all()

        cell = 0.003
        grid = {}
        for r in Report.query.all():
            grid.setdefault((round(r.lat / cell), round(r.lng / cell)), True)

        return jsonify({
            'contacts_count': contacts_count,
            'reports_total': reports_total,
            'danger_zones_count': len(grid),
            'recent_reports': [{
                'id': r.id, 'type': r.type, 'area': r.area or '',
                'created_at': r.created_at.isoformat() + 'Z'
            } for r in recent]
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/', methods=['GET'])
def home():
    return jsonify({'service': 'SafeRoute AI API', 'status': 'ok'}), 200


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(debug=False, host='0.0.0.0', port=port)
