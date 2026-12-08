# -*- encoding: utf-8 -*-
"""
Copyright (c) 2019 - present AppSeed.us
"""

# Flask modules
from flask import render_template, request, redirect, url_for, flash, jsonify, session
from jinja2 import TemplateNotFound
import bcrypt
import sqlite3

# App modules
from app import app, get_db
from app.notifications import (
    EMAIL_TEMPLATES,
    get_and_mark_notifications_read,
    record_time_card_notification,
    render_email_template,
)
# Role constants
ROLE_STUDENT = 'TA_STUDENT'
ROLE_MANAGER = 'TA_MANAGER'
ROLE_ADMIN = 'ADMIN'


@app.context_processor
def inject_toast_notifications():
    user_id = session.get('user_id')
    if user_id is None:
        return {'toast_notifications': []}
    return {
        'toast_notifications': get_and_mark_notifications_read(get_db(), user_id)
    }


def login_required(f):
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'Authentication required'}), 401
        return f(*args, **kwargs)
    wrapper.__name__ = f.__name__
    return wrapper

def role_required(*roles):
    def decorator(f):
        def wrapper(*args, **kwargs):
            if session.get('role') not in roles:
                return jsonify({'error': 'Insufficient permissions'}), 403
            return f(*args, **kwargs)
        wrapper.__name__ = f.__name__
        return wrapper
    return decorator

# App main route + generic routing
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/about')
def about():
    return render_template('about.html')

# Authentication endpoint
@app.route('/api/login', methods=['POST'])
def api_login():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')
    if not username or not password:
        return jsonify({'error': 'Username and password required'}), 400
    db = get_db()
    cur = db.cursor()
    sql = 'SELECT id, password_hash, role, deleted_at FROM users WHERE username=%s AND deleted_at IS NULL'
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    cur.execute(sql, (username,))
    user = cur.fetchone()
    cur.close()
    # Ensure the account is not soft‑deleted (deleted_at should be NULL)
    if user:
        deleted_at = user['deleted_at'] if isinstance(user, dict) else user['deleted_at']
        if deleted_at is not None:
            return jsonify({'error': 'Invalid credentials'}), 401
    if user and bcrypt.checkpw(password.encode('utf-8'), user['password_hash'].encode('utf-8')):
        session['user_id'] = user['id']
        session['role'] = user['role']
        return jsonify({'message': 'Login successful', 'role': user['role']})
    return jsonify({'error': 'Invalid credentials'}), 401

# Logout
@app.route('/api/logout', methods=['POST'])
def api_logout():
    session.clear()
    return jsonify({'message': 'Logged out'})


@app.route('/logout', methods=['GET', 'POST'])
def logout_page():
    session.clear()
    flash('Logged out.', 'success')
    return redirect(url_for('login_page'))


# ---------------------------------------------------------------------------
# Login page (HTML form)
@app.route('/login', methods=['GET', 'POST'])
def login_page():
    if request.method == 'GET':
        return render_template('login.html')
    # POST handling – authenticate and redirect
    # Accept form data or JSON payload
    data = request.form
    if not data:
        # Fallback to JSON if form is empty
        data = request.get_json(silent=True) or {}
    username = data.get('username')
    password = data.get('password')
    if not username or not password:
        error = 'Username and password required'
        return render_template('login.html', error=error), 400
    db = get_db()
    cur = db.cursor()
    sql = 'SELECT id, password_hash, role, deleted_at FROM users WHERE username=%s AND deleted_at IS NULL'
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    cur.execute(sql, (username,))
    user = cur.fetchone()
    cur.close()
    if user and bcrypt.checkpw(password.encode('utf-8'), user['password_hash'].encode('utf-8')):
        session['user_id'] = user['id']
        session['role'] = user['role']
        # Redirect users to the UI appropriate for their role.
        if user['role'] == ROLE_ADMIN:
            return redirect('/admin')
        if user['role'] == ROLE_MANAGER:
            return redirect(url_for('review_time_cards_page'))
        # TA users land on their time cards page
        return redirect('/time_cards')
    error = 'Invalid credentials'
    return render_template('login.html', error=error), 401

# ---------------------------------------------------------------------------
# Time Card CRUD endpoints (TA access)
from datetime import date, datetime
from flask import get_flashed_messages, flash

# ---------------------------------------------------------------------------
# TA Time Card UI pages

@app.route('/time_cards', methods=['GET', 'POST'])
@login_required
def ta_time_cards_page():
    user_id = session.get('user_id')
    db = get_db()
    cur = db.cursor()
    if request.method == 'POST':
        # Handle creation from the form (PRG pattern)
        form_data = request.form
        course_id = form_data.get('course_id')
        card_date = form_data.get('date')
        hours = form_data.get('hours')
        # Validation
        if not course_id or not card_date or not hours:
            flash('All fields are required', 'error')
        else:
            try:
                date_obj = datetime.strptime(card_date, '%Y-%m-%d').date()
                if date_obj > date.today():
                    raise ValueError('future')
                hrs = float(hours)
                if hrs < 0 or hrs > 24:
                    raise ValueError('hours')
            except Exception as e:
                if isinstance(e, ValueError) and str(e) == 'future':
                    flash('Date cannot be in the future', 'error')
                else:
                    flash('Invalid date or hours', 'error')
            else:
                sql_ins = 'INSERT INTO time_cards (user_id, course_id, date, hours, status) VALUES (%s, %s, %s, %s, %s)'
                if isinstance(db, sqlite3.Connection):
                    sql_ins = sql_ins.replace('%s', '?')
                cur.execute(sql_ins, (user_id, course_id, card_date, hrs, 'draft'))
                db.commit()
                flash('Time card created', 'success')
                # Redirect to avoid double POST
                cur.close()
                return redirect(url_for('ta_time_cards_page'))
        # After handling POST (including errors), fall through to re-query data
    # Get cards with course name and rejection reason
    sql = '''SELECT tc.id, tc.course_id, c.name AS course_name, tc.date, tc.hours, tc.status, tc.rejection_reason
             FROM time_cards tc JOIN courses c ON tc.course_id = c.id
             WHERE tc.user_id=%s AND tc.deleted_at IS NULL''' 
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    cur.execute(sql, (user_id,))
    rows = cur.fetchall()
    cards = [dict(row) for row in rows]
    # Get course list for dropdown
    cur.execute('SELECT id, name, code FROM courses WHERE deleted_at IS NULL')
    courses = [dict(r) for r in cur.fetchall()]
    cur.close()
    messages = get_flashed_messages(with_categories=True)
    return render_template('time_cards.html', cards=cards, courses=courses, messages=messages)


def _faculty_page_redirect():
    if 'user_id' not in session:
        flash('Please log in to continue.', 'error')
        return redirect(url_for('login_page'))
    if session.get('role') != ROLE_MANAGER:
        flash('Faculty access required.', 'error')
        return redirect(url_for('ta_time_cards_page'))
    return None


@app.route('/time_cards/<int:card_id>/submit', methods=['POST'])
def submit_time_card(card_id):
    if 'user_id' not in session:
        flash('Please log in to continue.', 'error')
        return redirect(url_for('login_page'))
    if session.get('role') != ROLE_STUDENT:
        flash('Only TAs can submit time cards.', 'error')
        return redirect(url_for('ta_time_cards_page'))

    db = get_db()
    cur = db.cursor()
    sql = 'SELECT status FROM time_cards WHERE id=%s AND user_id=%s AND deleted_at IS NULL'
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    cur.execute(sql, (card_id, session['user_id']))
    card = cur.fetchone()
    if not card or card['status'] != 'draft':
        cur.close()
        flash('Time card not found or cannot be submitted.', 'error')
        return redirect(url_for('ta_time_cards_page'))

    sql = '''UPDATE time_cards
             SET status=%s, submitted_by=%s, submitted_at=CURRENT_TIMESTAMP
             WHERE id=%s'''
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    cur.execute(sql, ('submitted', session['user_id'], card_id))
    db.commit()
    cur.close()
    record_time_card_notification(db, card_id, 'submitted')
    flash('Time card submitted for review.', 'success')
    return redirect(url_for('ta_time_cards_page'))


@app.route('/review_time_cards', methods=['GET'])
def review_time_cards_page():
    redirect_response = _faculty_page_redirect()
    if redirect_response:
        return redirect_response

    db = get_db()
    cur = db.cursor()
    sql = '''SELECT tc.id, tc.date, tc.hours, tc.status,
                    u.username AS ta_username, c.name AS course_name
             FROM time_cards tc
             JOIN users u ON tc.user_id = u.id
             JOIN courses c ON tc.course_id = c.id
             WHERE tc.status=%s AND tc.deleted_at IS NULL
             ORDER BY tc.date, tc.id'''
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    cur.execute(sql, ('submitted',))
    cards = [dict(row) for row in cur.fetchall()]
    cur.close()
    messages = get_flashed_messages(with_categories=True)
    return render_template('review_time_cards.html', cards=cards, messages=messages)


def _review_submitted_card(card_id, action, rejection_reason=None):
    redirect_response = _faculty_page_redirect()
    if redirect_response:
        return redirect_response

    if action == 'reject' and not (rejection_reason or '').strip():
        flash('A rejection reason is required.', 'error')
        return redirect(url_for('review_time_cards_page'))

    db = get_db()
    cur = db.cursor()
    sql = '''SELECT id FROM time_cards
             WHERE id=%s AND status=%s AND deleted_at IS NULL'''
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    cur.execute(sql, (card_id, 'submitted'))
    if not cur.fetchone():
        cur.close()
        flash('Submitted time card not found.', 'error')
        return redirect(url_for('review_time_cards_page'))

    faculty_id = session['user_id']
    if action == 'approve':
        sql = '''UPDATE time_cards
                 SET status=%s, approved_by=%s, approved_at=CURRENT_TIMESTAMP
                 WHERE id=%s AND status=%s AND deleted_at IS NULL'''
        params = ('approved', faculty_id, card_id, 'submitted')
        message = 'Time card approved.'
    elif action == 'reject':
        sql = '''UPDATE time_cards
                 SET status=%s, rejected_by=%s, rejected_at=CURRENT_TIMESTAMP,
                     rejection_reason=%s
                 WHERE id=%s AND status=%s AND deleted_at IS NULL'''
        params = ('draft', faculty_id, rejection_reason.strip(), card_id, 'submitted')
        message = 'Time card rejected and returned to draft.'
    else:
        sql = '''UPDATE time_cards
                 SET status=%s, cancelled_by=%s, cancelled_at=CURRENT_TIMESTAMP
                 WHERE id=%s AND status=%s AND deleted_at IS NULL'''
        params = ('cancelled', faculty_id, card_id, 'submitted')
        message = 'Time card cancelled.'
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    cur.execute(sql, params)
    if cur.rowcount != 1:
        db.rollback()
        cur.close()
        flash('Submitted time card could not be updated.', 'error')
        return redirect(url_for('review_time_cards_page'))
    db.commit()
    cur.close()
    event_type = {'approve': 'approved', 'reject': 'rejected', 'cancel': 'cancelled'}[action]
    record_time_card_notification(db, card_id, event_type, rejection_reason)
    flash(message, 'success')
    return redirect(url_for('review_time_cards_page'))


@app.route('/review_time_cards/<int:card_id>/approve', methods=['POST'])
def approve_time_card_page(card_id):
    return _review_submitted_card(card_id, 'approve')


@app.route('/review_time_cards/<int:card_id>/reject', methods=['POST'])
def reject_time_card_page(card_id):
    return _review_submitted_card(
        card_id, 'reject', request.form.get('rejection_reason', '')
    )


@app.route('/review_time_cards/<int:card_id>/cancel', methods=['POST'])
def cancel_submitted_time_card_page(card_id):
    return _review_submitted_card(card_id, 'cancel')

@app.route('/time_cards/<int:card_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_time_card_page(card_id):
    user_id = session.get('user_id')
    db = get_db()
    cur = db.cursor()
    # Verify ownership and draft status
    sql_check = 'SELECT * FROM time_cards WHERE id=%s AND user_id=%s AND status=%s AND deleted_at IS NULL'
    if isinstance(db, sqlite3.Connection):
        sql_check = sql_check.replace('%s', '?')
    cur.execute(sql_check, (card_id, user_id, 'draft'))
    card = cur.fetchone()
    if not card:
        cur.close()
        flash('Time card not found or cannot be edited', 'error')
        return redirect('/time_cards')
    if request.method == 'GET':
        # Load courses for dropdown
        cur.execute('SELECT id, name, code FROM courses WHERE deleted_at IS NULL')
        courses = [dict(r) for r in cur.fetchall()]
        cur.close()
        messages = get_flashed_messages(with_categories=True)
        return render_template('edit_time_card.html', card=dict(card), courses=courses, messages=messages)
    # POST handling – update
    data = request.form
    # Validation similar to API
    fields = []
    params = []
    error = False
    if 'course_id' in data and data['course_id']:
        fields.append('course_id=%s')
        params.append(data['course_id'])
    if 'date' in data and data['date']:
        try:
            datetime.strptime(data['date'], '%Y-%m-%d')
        except ValueError:
            flash('Invalid date format', 'error')
            error = True
        else:
            fields.append('date=%s')
            params.append(data['date'])
    if 'hours' in data and data['hours']:
        try:
            hrs = float(data['hours'])
        except ValueError:
            flash('Hours must be a number', 'error')
            error = True
        else:
            if hrs < 0 or hrs > 24:
                flash('Hours must be between 0 and 24', 'error')
                error = True
            else:
                fields.append('hours=%s')
                params.append(hrs)
    if error or not fields:
        # Re‑render edit page with submitted values and errors
        cur.execute('SELECT id, name, code FROM courses WHERE deleted_at IS NULL')
        courses = [dict(r) for r in cur.fetchall()]
        temp_card = dict(card)
        if 'course_id' in data:
            temp_card['course_id'] = data['course_id']
        if 'date' in data:
            temp_card['date'] = data['date']
        if 'hours' in data:
            temp_card['hours'] = data['hours']
        messages = get_flashed_messages(with_categories=True)
        cur.close()
        return render_template('edit_time_card.html', card=temp_card, courses=courses, messages=messages)
    params.append(card_id)
    sql_update = f"UPDATE time_cards SET {', '.join(fields)} WHERE id=%s"
    if isinstance(db, sqlite3.Connection):
        sql_update = sql_update.replace('%s', '?')
    cur.execute(sql_update, tuple(params))
    db.commit()
    cur.close()
    flash('Time card updated', 'success')
    return redirect('/time_cards')

# Cancel (soft‑delete) via POST from UI
@app.route('/time_cards/<int:card_id>/cancel', methods=['POST'])
@login_required
def cancel_time_card(card_id):
    user_id = session.get('user_id')
    db = get_db()
    cur = db.cursor()
    sql_check = 'SELECT user_id FROM time_cards WHERE id=%s AND deleted_at IS NULL'
    if isinstance(db, sqlite3.Connection):
        sql_check = sql_check.replace('%s', '?')
    cur.execute(sql_check, (card_id,))
    row = cur.fetchone()
    if not row:
        cur.close()
        flash('Time card not found', 'error')
        return redirect('/time_cards')
    if row['user_id'] != user_id:
        cur.close()
        flash('Permission denied', 'error')
        return redirect('/time_cards')
    sql_del = 'UPDATE time_cards SET deleted_at = CURRENT_TIMESTAMP WHERE id=%s'
    if isinstance(db, sqlite3.Connection):
        sql_del = sql_del.replace('%s', '?')
    cur.execute(sql_del, (card_id,))
    db.commit()
    cur.close()
    flash('Time card cancelled', 'success')
    return redirect('/time_cards')


@app.route('/api/time_cards', methods=['POST'])
@login_required
def api_create_time_card():
    # Accept JSON or form data
    data = request.get_json(silent=True) or request.form
    user_id = session.get('user_id')
    course_id = data.get('course_id')
    card_date_str = data.get('date')
    hours = data.get('hours')
    # Validation
    if not course_id or not card_date_str or hours is None:
        return jsonify({'error': 'course_id, date, and hours required'}), 400
    try:
        card_date = datetime.strptime(card_date_str, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'error': 'Invalid date format, expected YYYY-MM-DD'}), 400
    if card_date > date.today():
        return jsonify({'error': 'Date cannot be in the future'}), 400
    try:
        hrs = float(hours)
    except (TypeError, ValueError):
        return jsonify({'error': 'Hours must be a number'}), 400
    if hrs < 0 or hrs > 24:
        return jsonify({'error': 'Hours must be between 0 and 24'}), 400
    db = get_db()
    cur = db.cursor()
    sql = 'INSERT INTO time_cards (user_id, course_id, date, hours, status) VALUES (%s, %s, %s, %s, %s)'
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    cur.execute(sql, (user_id, course_id, card_date_str, hrs, 'draft'))
    db.commit()
    new_id = cur.lastrowid
    cur.close()
    return jsonify({'id': new_id, 'user_id': user_id, 'course_id': course_id, 'date': card_date_str, 'hours': hrs, 'status': 'draft'}), 201

@app.route('/api/time_cards', methods=['GET'])
@login_required
def api_list_time_cards():
    user_id = session.get('user_id')
    db = get_db()
    cur = db.cursor()
    sql = 'SELECT * FROM time_cards WHERE user_id=%s AND deleted_at IS NULL'
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    cur.execute(sql, (user_id,))
    rows = cur.fetchall()
    cards = [dict(row) for row in rows]
    cur.close()
    return jsonify(cards)

@app.route('/api/time_cards/<int:card_id>', methods=['PUT'])
@login_required
def api_update_time_card(card_id):
    user_id = session.get('user_id')
    data = request.get_json()
    # Only allow editing of own draft cards
    db = get_db()
    cur = db.cursor()
    sql_check = 'SELECT user_id, status FROM time_cards WHERE id=%s AND deleted_at IS NULL'
    if isinstance(db, sqlite3.Connection):
        sql_check = sql_check.replace('%s', '?')
    cur.execute(sql_check, (card_id,))
    row = cur.fetchone()
    if not row:
        cur.close()
        return jsonify({'error': 'Time card not found'}), 404
    if row['user_id'] != user_id:
        cur.close()
        return jsonify({'error': 'Permission denied'}), 403
    if row['status'] != 'draft':
        cur.close()
        return jsonify({'error': 'Only draft cards can be edited'}), 400
    # Process allowed fields: course_id, date, hours
    fields = []
    params = []
    if 'course_id' in data:
        fields.append('course_id=%s')
        params.append(data['course_id'])
    if 'date' in data:
        try:
            datetime.strptime(data['date'], '%Y-%m-%d')
        except ValueError:
            cur.close()
            return jsonify({'error': 'Invalid date format'}), 400
        fields.append('date=%s')
        params.append(data['date'])
    if 'hours' in data:
        try:
            hrs = float(data['hours'])
        except (TypeError, ValueError):
            cur.close()
            return jsonify({'error': 'Hours must be a number'}), 400
        if hrs < 0 or hrs > 24:
            cur.close()
            return jsonify({'error': 'Hours must be between 0 and 24'}), 400
        fields.append('hours=%s')
        params.append(hrs)
    if not fields:
        cur.close()
        return jsonify({'error': 'No updatable fields provided'}), 400
    params.append(card_id)
    sql_update = f"UPDATE time_cards SET {', '.join(fields)} WHERE id=%s"
    if isinstance(db, sqlite3.Connection):
        sql_update = sql_update.replace('%s', '?')
    cur.execute(sql_update, tuple(params))
    db.commit()
    cur.close()
    return jsonify({'message': 'Time card updated'}), 200

@app.route('/api/time_cards/<int:card_id>', methods=['DELETE'])
@login_required
def api_delete_time_card(card_id):
    user_id = session.get('user_id')
    db = get_db()
    cur = db.cursor()
    sql_check = 'SELECT user_id FROM time_cards WHERE id=%s AND deleted_at IS NULL'
    if isinstance(db, sqlite3.Connection):
        sql_check = sql_check.replace('%s', '?')
    cur.execute(sql_check, (card_id,))
    row = cur.fetchone()
    if not row:
        cur.close()
        return jsonify({'error': 'Time card not found'}), 404
    if row['user_id'] != user_id:
        cur.close()
        return jsonify({'error': 'Permission denied'}), 403
    # Soft delete
    sql_del = 'UPDATE time_cards SET deleted_at = CURRENT_TIMESTAMP WHERE id=%s'
    if isinstance(db, sqlite3.Connection):
        sql_del = sql_del.replace('%s', '?')
    cur.execute(sql_del, (card_id,))
    db.commit()
    cur.close()
    return jsonify({'message': 'Time card cancelled'}), 200

# ---------------------------------------------------------------------------
# Review workflow routes (Faculty/TA_MANAGER)

# TA submit own draft time card
@app.route('/api/time_cards/<int:card_id>/submit', methods=['POST'])
@login_required
def api_submit_time_card(card_id):
    user_id = session.get('user_id')
    db = get_db()
    cur = db.cursor()
    sql_check = 'SELECT status FROM time_cards WHERE id=%s AND user_id=%s AND deleted_at IS NULL'
    if isinstance(db, sqlite3.Connection):
        sql_check = sql_check.replace('%s', '?')
    cur.execute(sql_check, (card_id, user_id))
    row = cur.fetchone()
    if not row:
        cur.close()
        return jsonify({'error': 'Time card not found'}), 404
    if row['status'] != 'draft':
        cur.close()
        return jsonify({'error': 'Only draft cards can be submitted'}), 400
    sql_update = 'UPDATE time_cards SET status=%s, submitted_by=%s, submitted_at=CURRENT_TIMESTAMP WHERE id=%s'
    if isinstance(db, sqlite3.Connection):
        sql_update = sql_update.replace('%s', '?')
    cur.execute(sql_update, ('submitted', user_id, card_id))
    db.commit()
    cur.close()
    record_time_card_notification(db, card_id, 'submitted')
    return jsonify({'message': 'Time card submitted'}), 200

# Faculty list all submitted cards
@app.route('/api/review_time_cards', methods=['GET'])
@login_required
@role_required(ROLE_MANAGER)
def api_list_submitted_cards():
    db = get_db()
    cur = db.cursor()
    sql = 'SELECT * FROM time_cards WHERE status=%s AND deleted_at IS NULL'
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    cur.execute(sql, ('submitted',))
    rows = cur.fetchall()
    cards = [dict(row) for row in rows]
    cur.close()
    return jsonify(cards)

# Faculty approve submitted card
@app.route('/api/time_cards/<int:card_id>/approve', methods=['POST'])
@login_required
@role_required(ROLE_MANAGER)
def api_approve_time_card(card_id):
    db = get_db()
    cur = db.cursor()
    sql_check = 'SELECT status FROM time_cards WHERE id=%s AND status=%s AND deleted_at IS NULL'
    if isinstance(db, sqlite3.Connection):
        sql_check = sql_check.replace('%s', '?')
    cur.execute(sql_check, (card_id, 'submitted'))
    row = cur.fetchone()
    if not row:
        cur.close()
        return jsonify({'error': 'Submitted time card not found'}), 404
    sql_update = 'UPDATE time_cards SET status=%s, approved_by=%s, approved_at=CURRENT_TIMESTAMP WHERE id=%s'
    if isinstance(db, sqlite3.Connection):
        sql_update = sql_update.replace('%s', '?')
    cur.execute(sql_update, ('approved', session.get('user_id'), card_id))
    db.commit()
    cur.close()
    record_time_card_notification(db, card_id, 'approved')
    return jsonify({'message': 'Time card approved'}), 200

# Faculty reject submitted card with reason
@app.route('/api/time_cards/<int:card_id>/reject', methods=['POST'])
@login_required
@role_required(ROLE_MANAGER)
def api_reject_time_card(card_id):
    data = request.get_json(silent=True) or {}
    reason = data.get('rejection_reason')
    if not reason:
        return jsonify({'error': 'rejection_reason required'}), 400
    db = get_db()
    cur = db.cursor()
    sql_check = 'SELECT status FROM time_cards WHERE id=%s AND status=%s AND deleted_at IS NULL'
    if isinstance(db, sqlite3.Connection):
        sql_check = sql_check.replace('%s', '?')
    cur.execute(sql_check, (card_id, 'submitted'))
    row = cur.fetchone()
    if not row:
        cur.close()
        return jsonify({'error': 'Submitted time card not found'}), 404
    sql_update = '''UPDATE time_cards SET status=%s, rejected_by=%s, rejected_at=CURRENT_TIMESTAMP,
                    rejection_reason=%s, approved_by=NULL, approved_at=NULL WHERE id=%s'''
    if isinstance(db, sqlite3.Connection):
        sql_update = sql_update.replace('%s', '?')
    cur.execute(sql_update, ('draft', session.get('user_id'), reason, card_id))
    db.commit()
    cur.close()
    record_time_card_notification(db, card_id, 'rejected', reason)
    return jsonify({'message': 'Time card rejected'}), 200

# Faculty cancel a submitted card
@app.route('/api/time_cards/<int:card_id>/cancel_review', methods=['POST'])
@login_required
@role_required(ROLE_MANAGER)
def api_cancel_submitted_card(card_id):
    db = get_db()
    cur = db.cursor()
    sql_check = 'SELECT status FROM time_cards WHERE id=%s AND status=%s AND deleted_at IS NULL'
    if isinstance(db, sqlite3.Connection):
        sql_check = sql_check.replace('%s', '?')
    cur.execute(sql_check, (card_id, 'submitted'))
    row = cur.fetchone()
    if not row:
        cur.close()
        return jsonify({'error': 'Submitted time card not found'}), 404
    sql_update = 'UPDATE time_cards SET status=%s, cancelled_by=%s, cancelled_at=CURRENT_TIMESTAMP WHERE id=%s'
    if isinstance(db, sqlite3.Connection):
        sql_update = sql_update.replace('%s', '?')
    cur.execute(sql_update, ('cancelled', session.get('user_id'), card_id))
    db.commit()
    cur.close()
    record_time_card_notification(db, card_id, 'cancelled')
    return jsonify({'message': 'Time card cancelled by faculty'}), 200

# User CRUD endpoints (admin only)
@app.route('/api/users', methods=['GET'])
@role_required(ROLE_ADMIN)
def api_get_users():
    db = get_db()
    cur = db.cursor()
    cur.execute('SELECT id, username, role, deleted_at FROM users WHERE deleted_at IS NULL')
    rows = cur.fetchall()
    users = [dict(row) for row in rows]
    cur.close()
    return jsonify(users)

@app.route('/api/users', methods=['POST'])
@role_required(ROLE_ADMIN)
def api_create_user():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')
    role = data.get('role', ROLE_STUDENT)
    if not username or not password:
        return jsonify({'error': 'username and password required'}), 400
    pw_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    db = get_db()
    cur = db.cursor()
    sql = 'INSERT INTO users (username, password_hash, role) VALUES (%s, %s, %s)'
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    cur.execute(sql, (username, pw_hash, role))
    db.commit()
    user_id = cur.lastrowid
    cur.close()
    return jsonify({'id': user_id, 'username': username, 'role': role}), 201

@app.route('/api/users/<int:user_id>', methods=['PUT'])
@role_required(ROLE_ADMIN)
def api_update_user(user_id):
    data = request.get_json()
    username = data.get('username')
    role = data.get('role')
    updates = []
    params = []
    if username is not None:
        updates.append('username=%s')
        params.append(username)
    if role is not None:
        updates.append('role=%s')
        params.append(role)
    if not updates:
        return jsonify({'error': 'No fields to update'}), 400
    params.append(user_id)
    db = get_db()
    cur = db.cursor()
    set_clause = ', '.join(updates)
    sql = f"UPDATE users SET {set_clause} WHERE id=%s"
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    cur.execute(sql, tuple(params))
    db.commit()
    cur.close()
    return jsonify({'message': 'User updated'}), 200

@app.route('/api/users/<int:user_id>', methods=['DELETE'])
@role_required(ROLE_ADMIN)
def api_delete_user(user_id):
    db = get_db()
    cur = db.cursor()
    sql = 'UPDATE users SET deleted_at = CURRENT_TIMESTAMP WHERE id=%s'
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    cur.execute(sql, (user_id,))
    db.commit()
    cur.close()
    return jsonify({'message': 'User soft-deleted'}), 200

# Admin UI grid
@app.route('/admin')
def admin_page():
    # Redirect unauthenticated users to login page
    if 'user_id' not in session:
        return redirect('/login')
    # Only admins may access the admin UI
    if session.get('role') != ROLE_ADMIN:
        return redirect('/')
    return render_template('admin.html')


@app.route('/admin/notifications')
def admin_notification_templates_page():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    if session.get('role') != ROLE_ADMIN:
        return redirect(url_for('index'))
    templates = []
    preview_context = {
        'course_name': 'Introduction to Programming',
        'date': '2024-09-20',
        'hours': '2.00',
        'rejection_reason': 'Please correct the hours.',
    }
    for event_type, template in EMAIL_TEMPLATES.items():
        subject, body = render_email_template(event_type, preview_context)
        templates.append({
            'name': template['name'],
            'subject': subject,
            'body': body,
        })
    return render_template('notification_templates.html', templates=templates)


# Courses CRUD API (admin only)
@app.route('/api/courses', methods=['GET'])
@role_required(ROLE_ADMIN)
def api_get_courses():
    db = get_db()
    cur = db.cursor()
    cur.execute('SELECT id, name, code, deleted_at FROM courses WHERE deleted_at IS NULL')
    rows = cur.fetchall()
    courses = [dict(row) for row in rows]
    cur.close()
    return jsonify(courses)

@app.route('/api/courses/<int:course_id>', methods=['GET'])
@role_required(ROLE_ADMIN)
def api_get_course(course_id):
    db = get_db()
    cur = db.cursor()
    sql = 'SELECT id, name, code, deleted_at FROM courses WHERE id=%s AND deleted_at IS NULL'
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    cur.execute(sql, (course_id,))
    row = cur.fetchone()
    cur.close()
    if not row:
        return jsonify({'error': 'Course not found'}), 404
    return jsonify(dict(row))

@app.route('/api/courses', methods=['POST'])
@role_required(ROLE_ADMIN)
def api_create_course():
    data = request.get_json()
    name = data.get('name')
    code = data.get('code')
    if not name or not code:
        return jsonify({'error': 'name and code required'}), 400
    db = get_db()
    cur = db.cursor()
    sql = 'INSERT INTO courses (name, code) VALUES (%s, %s)'
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    try:
        cur.execute(sql, (name, code))
    except Exception as e:
        # Handle duplicate code or other integrity errors
        db.rollback()
        return jsonify({'error': str(e)}), 400
    db.commit()
    new_id = cur.lastrowid
    cur.close()
    return jsonify({'id': new_id, 'name': name, 'code': code}), 201

@app.route('/api/courses/<int:course_id>', methods=['PUT'])
@role_required(ROLE_ADMIN)
def api_update_course(course_id):
    data = request.get_json()
    name = data.get('name')
    code = data.get('code')
    if not name and not code:
        return jsonify({'error': 'No fields to update'}), 400
    db = get_db()
    cur = db.cursor()
    updates = []
    params = []
    if name:
        updates.append('name=%s')
        params.append(name)
    if code:
        updates.append('code=%s')
        params.append(code)
    params.append(course_id)
    set_clause = ', '.join(updates)
    sql = f'UPDATE courses SET {set_clause} WHERE id=%s'
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    try:
        cur.execute(sql, tuple(params))
    except Exception as e:
        db.rollback()
        return jsonify({'error': str(e)}), 400
    db.commit()
    cur.close()
    return jsonify({'message': 'Course updated'}), 200

@app.route('/api/courses/<int:course_id>', methods=['DELETE'])
@role_required(ROLE_ADMIN)
def api_delete_course(course_id):
    db = get_db()
    cur = db.cursor()
    sql = 'UPDATE courses SET deleted_at = CURRENT_TIMESTAMP WHERE id=%s'
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    cur.execute(sql, (course_id,))
    db.commit()
    cur.close()
    return jsonify({'message': 'Course soft-deleted'}), 200

# Courses admin UI page
@app.route('/admin/courses')
def admin_courses_page():
    if 'user_id' not in session:
        return redirect('/login')
    if session.get('role') != ROLE_ADMIN:
        return redirect('/')
    return render_template('courses.html')
