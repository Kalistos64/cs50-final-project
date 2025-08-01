import os
import sqlite3
import json
import io
import pandas as pd
from flask import g, send_file, make_response, jsonify

# Get the directory where the current file (app.py) is located
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, 'fr_new_nlu.db')

# Database connection function
def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE, check_same_thread=False)
        g.db.row_factory = sqlite3.Row  # Return rows as dictionaries
    return g.db

# Close the database connection after each request
def close_db(exception=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()

# Execute query function
def execute_db_query(query, args=(), commit=False):
    db = get_db()
    cursor = db.cursor()
    cursor.execute(query, args)
    if commit:
        db.commit()

    # Convert result rows to dictionaries
    rows = cursor.fetchall()
    return [dict(row) for row in rows] if rows else None

def clear_temporary_utterances():
    # Check if the table has any rows by executing the count query
    result = execute_db_query('SELECT COUNT(*) AS count FROM temporary_utterances')
    # If the result is not None and has rows, proceed with deletion
    if result and result[0]['count'] > 0:
        execute_db_query('DELETE FROM temporary_utterances', commit=True)
        execute_db_query('DELETE FROM sqlite_sequence WHERE name = "temporary_utterances"', commit=True)


def populate_utterance_db(utterances, database):
    for utt in utterances:
        utt_dict = utt if isinstance(utt, dict) else utt.to_dict()
        utt_dict["slotted_words"] = json.dumps(utt_dict["slotted_words"],ensure_ascii=False)
        

        execute_db_query(f'''
            INSERT INTO {database} (utterance, intent, slotted_words, language)
            VALUES (?, ?, ?, ?)
        ''', (utt_dict['text'], utt_dict['intent'], utt_dict['slotted_words'],utt_dict['language']), commit=True)

    
def utt_count(table):
    uttcount = execute_db_query(f'SELECT COUNT(*) AS count FROM {table}')
    return uttcount[0]['count'] if uttcount else 0


def download_data_as_excel(table_name, filename, sheet_name):
    data = execute_db_query(f"SELECT id, utterance, intent, slotted_words, language, creation, last_edited FROM {table_name}")
    data_dicts = [dict(row) for row in data]
    df = pd.DataFrame(data_dicts)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name)
    output.seek(0)
    return send_file(output, as_attachment=True, download_name=filename, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

def download_data_as_json(table_name, filename):
    data = execute_db_query(f"SELECT id, utterance, intent, slotted_words, language, creation, last_edited FROM {table_name}")
    data_dicts = [dict(row) for row in data]
    response = make_response(json.dumps(data_dicts))
    response.headers["Content-Disposition"] = f"attachment; filename={filename}"
    response.mimetype = "application/json"
    return response