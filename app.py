import random
import json
import re
import sys
from flask import Flask, render_template, request, redirect, url_for
from nlu_helpers import fetch_slot_infos, Slot, create_combinations, Utterance, delete_invalid, update_all_slotted_words, utts_to_text
from db_helpers import get_db, close_db, execute_db_query, utt_count, clear_temporary_utterances, populate_utterance_db,download_data_as_excel,download_data_as_json  # Import the database functions


app = Flask(__name__)

# Register the teardown request to close the database after each request
app.teardown_request(close_db)

@app.route("/")
def index():
    #clearns temporary_utterances table to restart a data generation
    clear_temporary_utterances()
    # fetch slot information as usual
    slot_infos = fetch_slot_infos()
    return render_template("index.html", slot_infos=slot_infos)

#logic for temporary utterances display
@app.route("/table", methods=['POST', 'GET'])
def table():
    if request.method == 'POST':
        # Get the slot structure and slot infos + utterance parameters (number, register, you_to_mode)
        slot_structures_dict = json.loads(request.form['slots'])
        num_utterances = request.form.get('num_utterances')
        register = request.form.get('register')
        you_to_mode_str = request.form.get('you_to_mode')
        you_to_mode = you_to_mode_str.lower() == 'true'
        language = 'FR'
        intent = request.form.get('intent')
        
        combinations = [combo for sublist in (
            create_combinations(slot_structure_dict, you_to_mode, register, num_utterances) 
            for slot_structure_dict in slot_structures_dict) 
            for combo in sublist]
        utterances = [Utterance(combo,intent = intent,language = language) for combo in combinations]
        utterances = delete_invalid(utterances)
        populate_utterance_db(utterances = utterances, database = 'temporary_utterances')

    #fetch infos for display    
    uttcount = utt_count('temporary_utterances')
    utterances_dict = execute_db_query('SELECT id, utterance, intent, slotted_words, language, creation, last_edited FROM temporary_utterances') or []
    all_slotted_words = update_all_slotted_words(utterances_dict) if utterances_dict else {}

    #optional: writes them to a text file
    if utterances_dict:
        utts_to_text(utterances_dict,all_slotted_words,uttcount)
    return render_template("table.html", utterances=utterances_dict, uttcount = uttcount), 200, {'Content-Type': 'text/html; charset=utf-8'}



#logic for all utterances display
@app.route("/all_utterances", methods=['GET', 'POST'])
def all_utterances():
    if request.method == 'POST':
        execute_db_query('''
            INSERT INTO all_utterances (utterance, intent, slotted_words, language, creation, last_edited)
            SELECT utterance, intent, slotted_words, language, creation, last_edited
            FROM temporary_utterances
        ''', commit=True)
        execute_db_query('DELETE FROM temporary_utterances', commit=True)
        execute_db_query('DELETE FROM sqlite_sequence WHERE name = "temporary_utterances"', commit=True)

    all_utterances = execute_db_query('SELECT id, utterance, intent, slotted_words, language, creation, last_edited FROM all_utterances') or []
    uttcount = utt_count('all_utterances')
    return render_template("all_utterances.html", utterances=all_utterances, uttcount = uttcount)

@app.route("/delete/<table>/<action>", methods=['POST'])
@app.route("/delete/<table>/<action>/<int:id>", methods=['POST'])
def delete_entries(table, action, id=None):
    # Safeguard against invalid table names
    if table not in ["temporary_utterances", "all_utterances"]:
        return render_template("error.html", error_message="Invalid table name."), 400
    
    # Handle deleting a specific entry by ID
    if action == "single" and id is not None:
        execute_db_query(f'DELETE FROM {table} WHERE id = ?', (id,), commit=True)

    # Handle deleting all entries
    elif action == "all":
        execute_db_query(f'DELETE FROM {table}', commit=True)

    # Handle deleting selected entries
    elif action == "selected":
        selected_ids = request.form.get('utterance_ids')
        if selected_ids:
            id_list = selected_ids.split(',')
            execute_db_query(
                f'DELETE FROM {table} WHERE id IN ({",".join(["?" for _ in id_list])})',
                tuple(id_list),
                commit=True
            )
        else:
            return render_template("error.html", error_message="No utterances selected for deletion."), 400

    # Invalid action safeguard
    else:
        return render_template("error.html", error_message="Invalid action."), 400
    
    # Redirect to the appropriate page based on the table
    return redirect(url_for('table' if table == "temporary_utterances" else 'all_utterances'))



@app.route("/filter_by_regex/<table_name>", methods=['POST'])
def filter_by_regex(table_name):
    # Ensure table_name is valid
    if table_name not in ["temporary_utterances", "all_utterances"]:
        return "Invalid table name", 400

    regex_pattern = request.form.get('regex_pattern')
    pattern = re.compile(regex_pattern)

    # Execute query based on the specified table
    utterances = execute_db_query(f'SELECT id, utterance, intent, slotted_words, language, creation, last_edited FROM {table_name}') or []
    filtered_utterances = [utt for utt in utterances if pattern.search(utt['utterance'])]

    # Determine template based on the table
    template = "all_utterances.html" if table_name == "all_utterances" else "table.html"
    return render_template(template, utterances=filtered_utterances)



@app.route("/download_excel/<table>")
def download_excel(table):
    if table not in ["temporary_utterances", "all_utterances"]:
        return "Invalid table name", 400
    filename = f"{table}.xlsx"
    sheet_name = "Utterances" if table == "temporary_utterances" else "All Utterances"
    return download_data_as_excel(table, filename, sheet_name)

@app.route("/download_json/<table>")
def download_json(table):
    if table not in ["temporary_utterances", "all_utterances"]:
        return "Invalid table name", 400
    filename = f"{table}.json"
    return download_data_as_json(table, filename)



@app.route("/add_politeness", methods=['POST'])
def add_politeness():
    try:
        percentage = int(request.form.get('percentage',0))
    except ValueError:
        return render_template("error.html", error_message="Please enter a valid percentage.")

    utterances = execute_db_query('SELECT id, utterance FROM temporary_utterances')
    num_to_update = max(1, len(utterances) * percentage // 100)
    selected_utterances = random.sample(utterances, num_to_update)

    for utt in selected_utterances:
        updated_text = f"s'il te plaît {utt['utterance']}" if random.choice([True, False]) else f"{utt['utterance']} s'il te plaît"
        execute_db_query(
            "UPDATE temporary_utterances SET utterance = ? WHERE id = ?",
            (updated_text, utt['id']),
            commit=True
        )

    return redirect(url_for('table'))