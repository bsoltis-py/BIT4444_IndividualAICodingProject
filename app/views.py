# -*- encoding: utf-8 -*-
"""
Copyright (c) 2019 - present AppSeed.us
"""

# Flask modules
from flask import render_template, request, redirect, url_for, flash, jsonify, session
from jinja2 import TemplateNotFound
import bcrypt
import json
import sqlite3
from pymysql.err import IntegrityError as MySQLIntegrityError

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
from datetime import date, datetime, timedelta
from flask import get_flashed_messages, flash


def _execute_audited_write(
    db, sql, params, entity_type, entity_id, action, actor_id, details
):
    cur = db.cursor()
    transaction_started = False
    try:
        if isinstance(db, sqlite3.Connection):
            db.execute('BEGIN')
        else:
            db.begin()
        transaction_started = True
        cur.execute(sql, params)
        rowcount = cur.rowcount
        if entity_id is None:
            entity_id = cur.lastrowid
        if rowcount:
            audit_sql = '''INSERT INTO audit_log
                           (entity_type, entity_id, action, actor_id, details)
                           VALUES (%s, %s, %s, %s, %s)'''
            if isinstance(db, sqlite3.Connection):
                audit_sql = audit_sql.replace('%s', '?')
            cur.execute(
                audit_sql,
                (
                    entity_type,
                    entity_id,
                    action,
                    actor_id,
                    json.dumps(details or {}),
                ),
            )
        db.commit()
        return entity_id, rowcount
    except Exception:
        if transaction_started:
            db.rollback()
        raise
    finally:
        cur.close()


def _parse_audit_filters():
    filters = {
        'entity_type': request.args.get('entity_type', '').strip(),
        'actor_id': request.args.get('actor_id', '').strip(),
        'start_date': request.args.get('start_date', '').strip(),
        'end_date': request.args.get('end_date', '').strip(),
    }
    errors = []
    if filters['entity_type'] and filters['entity_type'] not in {
        'user', 'course', 'time_card'
    }:
        errors.append('Choose a valid entity type.')

    actor_id = None
    if filters['actor_id']:
        try:
            actor_id = int(filters['actor_id'])
            if actor_id < 1:
                raise ValueError
        except ValueError:
            errors.append('Actor must be a positive user ID.')

    parsed_dates = {}
    for key, label in (('start_date', 'Start'), ('end_date', 'End')):
        if not filters[key]:
            continue
        try:
            parsed_date = datetime.strptime(filters[key], '%Y-%m-%d').date()
            if parsed_date.isoformat() != filters[key]:
                raise ValueError
            parsed_dates[key] = parsed_date
        except ValueError:
            errors.append(f'{label} date must use YYYY-MM-DD format.')
    if (
        'start_date' in parsed_dates
        and 'end_date' in parsed_dates
        and parsed_dates['start_date'] > parsed_dates['end_date']
    ):
        errors.append('Start date must not be after end date.')

    return filters, actor_id, parsed_dates, errors


def _get_audit_records(db, filters, actor_id, parsed_dates):
    conditions = []
    params = []
    if filters['entity_type']:
        conditions.append('a.entity_type=%s')
        params.append(filters['entity_type'])
    if actor_id is not None:
        conditions.append('a.actor_id=%s')
        params.append(actor_id)
    if 'start_date' in parsed_dates:
        conditions.append('a.`timestamp` >= %s')
        params.append(filters['start_date'] + ' 00:00:00')
    if 'end_date' in parsed_dates:
        exclusive_end = parsed_dates['end_date'] + timedelta(days=1)
        conditions.append('a.`timestamp` < %s')
        params.append(exclusive_end.strftime('%Y-%m-%d 00:00:00'))

    sql = '''SELECT a.id, a.entity_type, a.entity_id, a.action, a.actor_id,
                    a.`timestamp`, a.details, actor.username AS actor_username,
                    COALESCE(entity_user.username, entity_course.name,
                             card_user.username) AS entity_name,
                    card_user.username AS card_ta_username,
                    card_course.name AS card_course_name
             FROM audit_log a
             LEFT JOIN users actor ON actor.id=a.actor_id
             LEFT JOIN users entity_user
                 ON a.entity_type='user' AND entity_user.id=a.entity_id
             LEFT JOIN courses entity_course
                 ON a.entity_type='course' AND entity_course.id=a.entity_id
             LEFT JOIN time_cards card
                 ON a.entity_type='time_card' AND card.id=a.entity_id
             LEFT JOIN users card_user ON card_user.id=card.user_id
             LEFT JOIN courses card_course ON card_course.id=card.course_id'''
    if conditions:
        sql += ' WHERE ' + ' AND '.join(conditions)
    sql += ' ORDER BY a.`timestamp` DESC, a.id DESC'

    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    cur = db.cursor()
    cur.execute(sql, tuple(params))
    records = [dict(row) for row in cur.fetchall()]
    cur.close()
    for record in records:
        if isinstance(record['details'], str):
            record['details'] = json.loads(record['details'])
        if isinstance(record['timestamp'], datetime):
            record['timestamp'] = record['timestamp'].isoformat(sep=' ')
    return records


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
                card_id, _ = _execute_audited_write(
                    db,
                    sql_ins,
                    (user_id, course_id, card_date, hrs, 'draft'),
                    'time_card',
                    None,
                    'create',
                    user_id,
                    {'course_id': int(course_id), 'date': card_date, 'hours': hrs},
                )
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
    _execute_audited_write(
        db, sql, ('submitted', session['user_id'], card_id),
        'time_card', card_id, 'submit', session['user_id'],
        {'status': 'submitted'},
    )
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
    audit_action = {
        'approve': 'approve',
        'reject': 'reject',
        'cancel': 'cancel',
    }[action]
    audit_details = {'status': 'approved' if action == 'approve' else (
        'draft' if action == 'reject' else 'cancelled'
    )}
    if action == 'reject':
        audit_details['rejection_reason'] = rejection_reason.strip()
    _, rowcount = _execute_audited_write(
        db, sql, params, 'time_card', card_id, audit_action, faculty_id,
        audit_details,
    )
    if rowcount != 1:
        cur.close()
        flash('Submitted time card could not be updated.', 'error')
        return redirect(url_for('review_time_cards_page'))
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
    _execute_audited_write(
        db, sql_update, tuple(params), 'time_card', card_id, 'update',
        user_id,
        {'changes': {key: data[key] for key in data if key in {
            'course_id', 'date', 'hours'
        }}},
    )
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
    sql_check = '''SELECT user_id, status FROM time_cards
                   WHERE id=%s AND deleted_at IS NULL'''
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
    if row['status'] != 'draft':
        cur.close()
        flash('Only draft time cards can be cancelled.', 'error')
        return redirect('/time_cards')
    sql_del = 'UPDATE time_cards SET deleted_at=CURRENT_TIMESTAMP WHERE id=%s'
    if isinstance(db, sqlite3.Connection):
        sql_del = sql_del.replace('%s', '?')
    _execute_audited_write(
        db, sql_del, (card_id,), 'time_card', card_id, 'delete', user_id,
        {'soft_deleted': True},
    )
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
    new_id, _ = _execute_audited_write(
        db, sql, (user_id, course_id, card_date_str, hrs, 'draft'),
        'time_card', None, 'create', user_id,
        {'course_id': int(course_id), 'date': card_date_str, 'hours': hrs},
    )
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
    _execute_audited_write(
        db, sql_update, tuple(params), 'time_card', card_id, 'update',
        user_id,
        {'changes': {key: data[key] for key in data if key in {
            'course_id', 'date', 'hours'
        }}},
    )
    cur.close()
    return jsonify({'message': 'Time card updated'}), 200

@app.route('/api/time_cards/<int:card_id>', methods=['DELETE'])
@login_required
def api_delete_time_card(card_id):
    user_id = session.get('user_id')
    db = get_db()
    cur = db.cursor()
    sql_check = '''SELECT user_id, status FROM time_cards
                   WHERE id=%s AND deleted_at IS NULL'''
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
        return jsonify({'error': 'Only draft cards can be cancelled'}), 400
    # Soft delete
    sql_del = 'UPDATE time_cards SET deleted_at=CURRENT_TIMESTAMP WHERE id=%s'
    if isinstance(db, sqlite3.Connection):
        sql_del = sql_del.replace('%s', '?')
    _execute_audited_write(
        db, sql_del, (card_id,), 'time_card', card_id, 'delete', user_id,
        {'soft_deleted': True},
    )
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
    _execute_audited_write(
        db, sql_update, ('submitted', user_id, card_id),
        'time_card', card_id, 'submit', user_id,
        {'status': 'submitted'},
    )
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
    _execute_audited_write(
        db, sql_update, ('approved', session.get('user_id'), card_id),
        'time_card', card_id, 'approve', session.get('user_id'),
        {'status': 'approved'},
    )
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
    if not isinstance(reason, str) or not reason.strip():
        return jsonify({'error': 'rejection_reason required'}), 400
    reason = reason.strip()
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
    _execute_audited_write(
        db, sql_update,
        ('draft', session.get('user_id'), reason, card_id),
        'time_card', card_id, 'reject', session.get('user_id'),
        {'status': 'draft', 'rejection_reason': reason},
    )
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
    _execute_audited_write(
        db, sql_update, ('cancelled', session.get('user_id'), card_id),
        'time_card', card_id, 'cancel', session.get('user_id'),
        {'status': 'cancelled'},
    )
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
    user_id, _ = _execute_audited_write(
        db, sql, (username, pw_hash, role), 'user', None, 'create',
        session.get('user_id'), {'username': username, 'role': role},
    )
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
    _, changed = _execute_audited_write(
        db, sql, tuple(params), 'user', user_id, 'update',
        session.get('user_id'),
        {'changes': {
            key: value for key, value in (
                ('username', username), ('role', role)
            ) if value is not None
        }},
    )
    cur.close()
    return jsonify({'message': 'User updated'}), 200

@app.route('/api/users/<int:user_id>', methods=['DELETE'])
@role_required(ROLE_ADMIN)
def api_delete_user(user_id):
    db = get_db()
    cur = db.cursor()
    sql = '''UPDATE users SET deleted_at = CURRENT_TIMESTAMP
             WHERE id=%s AND deleted_at IS NULL'''
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    _execute_audited_write(
        db, sql, (user_id,), 'user', user_id, 'delete',
        session.get('user_id'), {'soft_deleted': True},
    )
    cur.close()
    return jsonify({'message': 'User soft-deleted'}), 200

# Admin UI grid
@app.route('/admin')
def admin_page():
    # Redirect unauthenticated users to login page
    if 'user_id' not in session:
        flash('Please log in to continue.', 'error')
        return redirect('/login')
    # Only admins may access the admin UI
    if session.get('role') != ROLE_ADMIN:
        flash('Administrator access required.', 'error')
        return redirect('/')
    db = get_db()
    cur = db.cursor()
    cur.execute(
        'SELECT id, username, role FROM users WHERE deleted_at IS NULL ORDER BY id'
    )
    users = [dict(row) for row in cur.fetchall()]
    cur.close()
    return render_template('admin.html', users=users)


def _admin_page_access_redirect():
    if 'user_id' not in session:
        flash('Please log in to continue.', 'error')
        return redirect(url_for('login_page'))
    if session.get('role') != ROLE_ADMIN:
        flash('Administrator access required.', 'error')
        return redirect(url_for('index'))
    return None


def _page_username_exists(db, username, excluding_user_id=None):
    sql = 'SELECT id FROM users WHERE username=%s'
    params = [username]
    if excluding_user_id is not None:
        sql += ' AND id<>%s'
        params.append(excluding_user_id)
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    cur = db.cursor()
    cur.execute(sql, tuple(params))
    exists = cur.fetchone() is not None
    cur.close()
    return exists


def _is_duplicate_username_error(error):
    if isinstance(error, sqlite3.IntegrityError):
        return 'users.username' in str(error)
    return getattr(error, 'args', (None,))[0] == 1062


@app.route('/admin/users', methods=['POST'])
def admin_create_user():
    access_redirect = _admin_page_access_redirect()
    if access_redirect:
        return access_redirect

    username = request.form.get('username', '').strip()
    password = request.form.get('password', '')
    role = request.form.get('role', '')
    if not username or not password.strip():
        flash('Username and password are required.', 'error')
        return redirect(url_for('admin_page'))
    if role not in (ROLE_STUDENT, ROLE_MANAGER, ROLE_ADMIN):
        flash('Choose a valid user role.', 'error')
        return redirect(url_for('admin_page'))

    db = get_db()
    if _page_username_exists(db, username):
        flash('That username already exists.', 'error')
        return redirect(url_for('admin_page'))

    password_hash = bcrypt.hashpw(
        password.encode('utf-8'), bcrypt.gensalt()
    ).decode('utf-8')
    sql = 'INSERT INTO users (username, password_hash, role) VALUES (%s, %s, %s)'
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    try:
        _execute_audited_write(
            db, sql, (username, password_hash, role), 'user', None, 'create',
            session.get('user_id'), {'username': username, 'role': role},
        )
    except (sqlite3.IntegrityError, MySQLIntegrityError) as error:
        if not _is_duplicate_username_error(error):
            raise
        flash('That username already exists.', 'error')
    else:
        flash('User created.', 'success')
    return redirect(url_for('admin_page'))


@app.route('/admin/users/<int:user_id>/edit', methods=['POST'])
def admin_edit_user(user_id):
    access_redirect = _admin_page_access_redirect()
    if access_redirect:
        return access_redirect

    username = request.form.get('username', '').strip()
    role = request.form.get('role', '')
    password = request.form.get('password', '')
    if not username:
        flash('Username is required.', 'error')
        return redirect(url_for('admin_page'))
    if role not in (ROLE_STUDENT, ROLE_MANAGER, ROLE_ADMIN):
        flash('Choose a valid user role.', 'error')
        return redirect(url_for('admin_page'))
    if password and not password.strip():
        flash('New password cannot be blank.', 'error')
        return redirect(url_for('admin_page'))

    db = get_db()
    cur = db.cursor()
    sql = 'SELECT id FROM users WHERE id=%s AND deleted_at IS NULL'
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    cur.execute(sql, (user_id,))
    user = cur.fetchone()
    cur.close()
    if not user:
        flash('User not found.', 'error')
        return redirect(url_for('admin_page'))
    if _page_username_exists(db, username, excluding_user_id=user_id):
        flash('That username already exists.', 'error')
        return redirect(url_for('admin_page'))

    updates = ['username=%s', 'role=%s']
    params = [username, role]
    if password:
        updates.append('password_hash=%s')
        params.append(
            bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        )
    params.append(user_id)
    sql = f"UPDATE users SET {', '.join(updates)} WHERE id=%s AND deleted_at IS NULL"
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    try:
        _execute_audited_write(
            db, sql, tuple(params), 'user', user_id, 'update',
            session.get('user_id'),
            {'changes': {'username': username, 'role': role,
                         'password_changed': bool(password)}},
        )
    except (sqlite3.IntegrityError, MySQLIntegrityError) as error:
        if not _is_duplicate_username_error(error):
            raise
        flash('That username already exists.', 'error')
    else:
        flash('User updated.', 'success')
    return redirect(url_for('admin_page'))


@app.route('/admin/users/<int:user_id>/delete', methods=['POST'])
def admin_delete_user(user_id):
    access_redirect = _admin_page_access_redirect()
    if access_redirect:
        return access_redirect
    if user_id == session.get('user_id'):
        flash('You cannot delete your own account.', 'error')
        return redirect(url_for('admin_page'))

    db = get_db()
    sql = '''UPDATE users SET deleted_at=CURRENT_TIMESTAMP
             WHERE id=%s AND deleted_at IS NULL'''
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    _, changed = _execute_audited_write(
        db, sql, (user_id,), 'user', user_id, 'delete',
        session.get('user_id'), {'soft_deleted': True},
    )
    if changed:
        flash('User deleted.', 'success')
    else:
        flash('User not found.', 'error')
    return redirect(url_for('admin_page'))


@app.route('/admin/audit', methods=['GET'])
def admin_audit_page():
    wants_json = (
        request.args.get('format') == 'json'
        or request.accept_mimetypes.best_match(
            ['text/html', 'application/json']
        ) == 'application/json'
    )
    if 'user_id' not in session:
        if wants_json:
            return jsonify({'error': 'Authentication required'}), 401
        flash('Please log in to continue.', 'error')
        return redirect(url_for('login_page'))
    if session.get('role') != ROLE_ADMIN:
        if wants_json:
            return jsonify({'error': 'Insufficient permissions'}), 403
        flash('Administrator access required.', 'error')
        return redirect(url_for('index'))

    filters, actor_id, parsed_dates, errors = _parse_audit_filters()
    if errors and wants_json:
        return jsonify({'error': 'Invalid filters', 'details': errors}), 400
    for error in errors:
        flash(error, 'error')

    db = get_db()
    audit_records = (
        _get_audit_records(db, filters, actor_id, parsed_dates)
        if not errors else []
    )
    if wants_json:
        return jsonify(audit_records)

    cur = db.cursor()
    cur.execute('''SELECT id, username, deleted_at
                   FROM users ORDER BY username''')
    actors = [dict(row) for row in cur.fetchall()]
    cur.execute('''SELECT tc.id, tc.date, tc.hours, tc.status,
                          tc.submitted_at, tc.approved_at, tc.rejected_at,
                          tc.rejection_reason, tc.cancelled_at, tc.deleted_at,
                          tc.created_at, tc.updated_at,
                          ta.username AS ta_username,
                          ta.deleted_at AS ta_deleted_at,
                          course.name AS course_name, course.code AS course_code,
                          course.deleted_at AS course_deleted_at,
                          submitter.username AS submitted_by_username,
                          approver.username AS approved_by_username,
                          rejector.username AS rejected_by_username,
                          canceller.username AS cancelled_by_username
                   FROM time_cards tc
                   LEFT JOIN users ta ON ta.id=tc.user_id
                   LEFT JOIN courses course ON course.id=tc.course_id
                   LEFT JOIN users submitter ON submitter.id=tc.submitted_by
                   LEFT JOIN users approver ON approver.id=tc.approved_by
                   LEFT JOIN users rejector ON rejector.id=tc.rejected_by
                   LEFT JOIN users canceller ON canceller.id=tc.cancelled_by
                   ORDER BY tc.date DESC, tc.id DESC''')
    cards = [dict(row) for row in cur.fetchall()]
    cur.close()
    messages = get_flashed_messages(with_categories=True)
    return render_template(
        'audit.html',
        audit_records=audit_records,
        cards=cards,
        actors=actors,
        filters=filters,
        messages=messages,
    )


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
        new_id, _ = _execute_audited_write(
            db, sql, (name, code), 'course', None, 'create',
            session.get('user_id'), {'name': name, 'code': code},
        )
    except Exception as e:
        # Handle duplicate code or other integrity errors
        db.rollback()
        return jsonify({'error': str(e)}), 400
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
        _execute_audited_write(
            db, sql, tuple(params), 'course', course_id, 'update',
            session.get('user_id'),
            {'changes': {
                key: value for key, value in (
                    ('name', name), ('code', code)
                ) if value
            }},
        )
    except Exception as e:
        db.rollback()
        return jsonify({'error': str(e)}), 400
    cur.close()
    return jsonify({'message': 'Course updated'}), 200

@app.route('/api/courses/<int:course_id>', methods=['DELETE'])
@role_required(ROLE_ADMIN)
def api_delete_course(course_id):
    db = get_db()
    cur = db.cursor()
    sql = '''UPDATE courses SET deleted_at = CURRENT_TIMESTAMP
             WHERE id=%s AND deleted_at IS NULL'''
    if isinstance(db, sqlite3.Connection):
        sql = sql.replace('%s', '?')
    _execute_audited_write(
        db, sql, (course_id,), 'course', course_id, 'delete',
        session.get('user_id'), {'soft_deleted': True},
    )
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
