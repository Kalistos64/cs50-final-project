from db_helpers import *
import json
import random
import itertools
import sys
import copy
import re



def fetch_slot_infos():
    slots = execute_db_query("SELECT name, description, no_combination, category, domain, id, notes FROM slots WHERE notes IS NULL OR notes NOT LIKE '%invisible%'")
    for slot in slots:
        if slot['category'] == 'entity':
            slot_words = execute_db_query(f"SELECT text FROM {slot['category']} WHERE slot_id = {slot['id']} LIMIT 10")
        else:
            slot_words = execute_db_query(f"SELECT text FROM {slot['category']} WHERE slot_id = {slot['id']}")
        
        # check if slot_words is empty and assign accordingly
        if not slot_words:
            slot['words'] = ['']  
        else:
            slot['words'] = [word['text'] for word in slot_words]
    
    return slots

class Slot:
    def __init__(self, slot_data,register, you_to_mode):
        self.type = slot_data['type'].lower() #standard/custom
        self.category = slot_data['category'].lower() #verbs, nouns ....
        self.name = slot_data['name'].lower()
        self.parameters = json.loads(slot_data["parameters"]) if "parameters" in slot_data and slot_data["parameters"] else None
        self.you_to_mode = you_to_mode
        self.register = register.lower()
        self.words = self.fetch_words(slot_data)


    def fetch_words(self, slot_data):
        if self.type =='custom': #default parameters for nouns
            rows = [
            {
                "text": word,
                "category": slot_data["category"],
                **(
                    {"determiner_type": None, "gender": "m", "number": "sg"} 
                    if slot_data["category"] == "nouns" 
                    else {}
                )
            }
            for word in slot_data["words"]
        ]


        elif self.type =='standard':
            if self.category =='entities':
                number = self.parameters["number"]
                if self.parameters.get("combination") == 'no_combination':
                    row = create_dictionary(text = f"placeholder:{self.name}", category = self.category, number = number, determiner_type = self.parameters["determiner_type"])
                    rows = [row]
                elif self.parameters.get("combination") == 'combination':
                    determiner_type = self.parameters['determiner_type']
                    numberquery =""
                    if number == "plural_only":
                        numberquery = "AND number ='pl'"
                    elif number == "singular_only":
                        numberquery = "AND number ='sg'"
                    rows = execute_db_query(f"""
                        SELECT text, gender, number,entities.category AS updated_category,'{determiner_type}' as determiner_type FROM entities
                        JOIN slots ON slots.id =entities.slot_id 
                        WHERE slots.name = ?
                        {numberquery}
                    """, (self.name,))
            elif self.category == 'question_structures':
                no_you_to_query = ""  # Set a default value
                if self.you_to_mode and self.name == "order":
                    no_you_to_query = "AND question_structures.notes != 'no_que_tu'"
                
                rows = execute_db_query(f'''
                    SELECT text, required_verb_mode,question_structures.notes
                    FROM question_structures 
                    JOIN slots ON slots.id =question_structures.slot_id 
                    WHERE slots.name = ?
                    {no_you_to_query}
                ''', (self.name,))

            elif self.category == 'nouns':
                number = self.parameters['number']
                determiner_type = self.parameters['determiner_type']
                if number == 'all':
                    numberquery = ""
                elif number == "singular_only":
                    numberquery = "AND number = 'sg'"
                elif number == 'plural_only':
                    numberquery = "AND number = 'pl'"
                rows = execute_db_query(f"SELECT text, gender, number, nouns.notes, '{determiner_type}' AS determiner_type FROM nouns JOIN slots ON slots.id = nouns.slot_id WHERE slots.name = ? {numberquery}", (self.name,))
            
            elif self.category == 'verbs':
                selected_mode = self.parameters["mode"]
                transitivity_query =""
                registerquery =""
                if self.register == 'neutral':
                    registerquery = "AND (register IS NULL)"
                elif self.register == 'with formal':
                    registerquery = "AND (register ='formal' OR register IS NULL)"
                elif self.register == 'with informal':
                    registerquery = "AND (register ='informal' OR register IS NULL)"
                if self.parameters["transitivity"] == "intransitive_only":
                    transitivity_query = "AND transitive = 0"
                elif self.parameters["transitivity"] == "transitive_only":
                    transitivity_query = "AND transitive = 1"
                rows = execute_db_query(f'''
                        SELECT text, verbs.notes, transitive, following_structure,'{selected_mode}' AS selected_mode, conjugation_table, attached_particle, detached_particle
                        FROM verbs
                        JOIN slots ON slots.id = verbs.slot_id
                        WHERE slots.name = ?
                        {registerquery}
                        {transitivity_query}
                    ''', (self.name,))
            elif self.category == 'qualifiers':
                rows = execute_db_query('''
                        SELECT text, nature, f_sg,m_sg,f_pl,m_pl,before_noun
                        FROM qualifiers
                        JOIN slots ON slots.id = qualifiers.slot_id
                        WHERE slots.name = ?
                    ''', (self.name,))
                
            elif self.category == 'particles':
                rows = execute_db_query(f"SELECT text, role FROM particles JOIN slots ON slots.id = particles.slot_id WHERE slots.name = ?", (self.name,))
            
        words = [Word(type = self.type, category=self.category,slot_name=self.name, text = row["text"] , parameters=row) for row in rows]
        
        return words
    
class Word:
    def __init__(self, type, category, slot_name, text, parameters = None):
        self.type = type #standard or custom do I need this?
        self.category = category #verbs, question_structures ...
        self.slot_name = slot_name
        self.text = text
        self.final_text = text
        self.slotted_text = text
        self.parameters = parameters
        self.determiner_type = None
        if "updated_category" in parameters:
            self.category = parameters["updated_category"]
        
        #assign extra infos 
        if self.category == 'question_structures':
            self.required_verbal_form = self.parameters["required_verb_mode"]
            self.inversion = self.parameters["notes"] == 'inversion'
            self.inversion_two = self.parameters["notes"] == 'inversion_two' #fix and merge the two inversion concepts

        elif self.category == 'nouns':
            self.gender = self.parameters["gender"]
            self.number = self.parameters["number"]
            self.person = 6 if self.number == 'pl' else 3
            self.determiner_type = self.parameters["determiner_type"]
            self.no_determiner = self.parameters.get("notes") == 'pronoun'

        elif self.category == 'verbs':
            self.person = 2
            self.inversion = False
            self.following_structure = self.parameters["following_structure"]
            self.notes = self.parameters["notes"]
            self.verbal_form = self.parameters["selected_mode"]
            self.conjugation_table = self.parameters["conjugation_table"]
            self.attached_particle = self.parameters["attached_particle"]
            self.detached_particle = self.parameters["detached_particle"]
            self.inversion_pronoun = ""
        
        elif self.category == 'particles':
            self.role = self.parameters['role']

        elif self.category == 'qualifiers':
            self.before_noun = bool(self.parameters["before_noun"])

    def find_determiner(self):
        if self.determiner_type == None or self.no_determiner or self.determiner_type == "no_determiner":
            self.determiner = ""
        else:
            if self.determiner_type == "definite_indefinite":
                self.determiner_type = random.choice(['definite','indefinite'])
            if self.determiner_type == "definite_demonstrative":
                self.determiner_type = random.choice(['definite','demonstrative'])
            if self.determiner_type == "definite_possessive":
                self.determiner_type = random.choice(['definite','possessive'])
            if self.determiner_type == "possessive_demonstrative":
                self.determiner_type = random.choice(['demonstrative','possessive'])
            if self.determiner_type != 'indefinite' and self.number =='u':
                self.number = 'sg'
            person_query = "AND person = 1" if self.determiner_type == "possessive" else ""
            result = execute_db_query(f"SELECT text FROM determiners WHERE gender = ? AND number = ? AND type = ? {person_query}", (self.gender, self.number, self.determiner_type))
            determiners = [row["text"] for row in result] if result else []        
            self.determiner = random.choice(determiners) if determiners else None

    def find_adjective_form(self, gender, number):
        if number == 'u':
            number = 'sg'
        grammatical_features = f"{gender}_{number}"
            
        result = execute_db_query(f'SELECT {grammatical_features} AS text FROM qualifiers WHERE text = ?', (self.text,))
        text = result[0]["text"] if result else None

        if text:
            self.final_text = text
            self.slotted_text = self.final_text
        else:
            raise ValueError("No matching adjective form found for specified criteria.")
        
    def conjugate(self, structural_verbal_form,person):
        #only allows the question_type verbal form if the parameters is default during slot fetching
        if self.verbal_form == 'default':
            self.verbal_form = structural_verbal_form
        elif self.verbal_form == 'imperative_infinitive':
            self.verbal_form = random.choice(["imperative","infinitive"])
        elif self.verbal_form == 'passe_compose':
            person = 1
        if self.verbal_form == 'infinitive':
            result = execute_db_query('SELECT conjugation_table AS text FROM verbs WHERE text = ?', (self.text,))
            text = result[0]["text"] if result else None
        else:
            result = execute_db_query('SELECT form AS text FROM conjugations JOIN verbs ON verbs.conjugation_table = conjugations.conjugation_table WHERE conjugations.conjugation_table = ? AND mode = ? AND person = ?', (self.conjugation_table,self.verbal_form, person))
            text = result[0]["text"] if result else None


        if text:
            self.slotted_text = text
            self.final_text = text if structural_verbal_form != 'subjunctive' else " que tu " + text
            if person == 1:
                self.final_text = "je " + self.final_text
        else:
            self.final_text =""

    def replace_placeholder(self):
        numberquery =""
        if self.parameters["number"] == "plural_only":
            numberquery = "AND number ='pl'"
        elif self.parameters["number"] == "singular_only":
            numberquery = "AND number ='sg'"
        #handles names being in a different database
        if self.text == "placeholder:nom":
            database = "mostgivennames1000"
        else:
            database = "entities"
        results = execute_db_query(f"""
                        SELECT text, gender, number, {database}.category, {database}.notes FROM {database}
                        JOIN slots ON slots.id ={database}.slot_id 
                        WHERE slots.name = ?
                        {numberquery}
                    """, (self.slot_name,))
        final_result = random.choice(results)
        self.category = final_result["category"]
        self.final_text = final_result["text"]
        self.slotted_text = self.final_text
        if final_result["category"] == 'nouns':
            self.gender = final_result["gender"]
            self.number = final_result["number"]
            self.determiner_type = self.parameters["determiner_type"]
            self.no_determiner = False
            self.find_determiner()
            # self.final_text = self.determiner + " " + self.final_text


    def to_dict(self):
        return{
            'text':self.text,
            'final_text':self.final_text,
            'slotted_text':self.slotted_text,
            'slot_name':self.slot_name,
            'category':self.category
        }

class Utterance:
    def __init__(self, words, intent, language):
        self.words = words
        self.structural_required_verbal_form = 'infinitive' #default form in case there is no question_structure
        self.required_person = 2
        self.q_structure_is_introduced = False
        self.delete = False
        self.fetch_words_final_form()
        self.text = self.create_textual_utt()
        self.text = self.reformat()
        self.slotted_words = self.fetch_slotted_words()
        self.language = language
        
        self.intent = intent

    def fetch_words_final_form(self):
        for i in range(len(self.words)):
            if self.words[i].category == "question_structures": #TO_DO:inversion etc ...
                self.structural_required_verbal_form = self.words[i].required_verbal_form
                if self.words[i].slot_name == "which":
                    gender = self.words[i+1].gender
                    number = self.words[i+1].number
                    quel_est_mapping = {
                        ('m', 'sg'): "quel",
                        ('f', 'sg'): "quelle",
                        ('m', 'pl'): "quels",
                        ('f', 'pl'): "quelles"
                    }
                    self.words[i].final_text = quel_est_mapping.get((gender, number), "quel est")
                    self.words[i+1].no_determiner = True
                    continue
                if self.words[i].slot_name == "whatis":
                    gender = self.words[i+1].gender
                    number = self.words[i+1].number
                    quel_est_mapping = {
                        ('m', 'sg'): "quel est",
                        ('f', 'sg'): "quelle est",
                        ('m', 'pl'): "quels sont",
                        ('f', 'pl'): "quelles sont"
                    }
                    self.words[i].final_text = quel_est_mapping.get((gender, number), "quel est")
                    continue
                if self.words[i].slot_name == "whatisit" and i == len(self.words) - 1:
                    self.words[i].final_text = self.words[i].text
                    continue
                if self.q_structure_is_introduced == True:
                    self.words[i].final_text =""
                if self.words[i].slot_name not in['order','howto','whatisit']: # put the number of the same verb as the same as the next noun
                    self.required_person = self.words[i+1].person
                    self.required_gender = self.words[i+1].gender
                    self.required_number = self.words[i+1].number
                if self.words[i].inversion:
                    verb_found = False
                    for j in range(i + 1, len(self.words)):
                        if self.words[j].category == 'verbs':
                            verb_found = True
                            pronoun_map = {
                                ('sg', 'm'): "-il",
                                ('sg', 'f'): "-elle",
                                ('pl', 'm'): "-ils",
                                ('pl', 'f'): "-elles"
                            }
                            self.words[j].inversion_pronoun = pronoun_map.get((self.required_number, self.required_gender), "")
                            break
                    if not verb_found:
                        raise ValueError("No verb in the sentence!")
            elif self.words[i].category == "verbs":
                self.words[i].conjugate(self.structural_required_verbal_form,self.required_person)
                self.structural_required_verbal_form = self.words[i].verbal_form
            elif self.words[i].category == "nouns":
                self.words[i].find_determiner()
            elif self.words[i].category == "entities":
                self.words[i].replace_placeholder()
            elif self.words[i].category == "qualifiers" and self.words[i].parameters["nature"] == 'adjective':
                if self.words[i-1].category == "nouns":
                    self.words[i].find_adjective_form(self.words[i-1].gender, self.words[i-1].number)
                else:
                    try:
                        self.words[i].find_adjective_form(self.required_gender, self.required_number)
                    except ValueError:
                        self.words[i].final_text = self.words[i].slotted_word = self.words[i].text
            elif self.words[i].category == "particles":
                if self.words[i].role == "coordinating conjunction":
                    self.q_structure_is_introduced = True



    def create_textual_utt(self):
        utterance = ""
        for i in range(len(self.words)):
            if self.words[i].category == "question_structures" and self.words[i].inversion_two:
                try:
                    self.words[i + 1], self.words[i + 2] = self.words[i + 2], self.words[i + 1]
                except IndexError:
                    raise ValueError(f"Missing words for inversion at position {i}. Unable to proceed.")

            if self.words[i].category == 'qualifiers':
                try:
                    form = self.words[i].final_text
                except IndexError:
                    raise ValueError("The adjective is missing a previous noun.")
                
            elif self.words[i].category == 'nouns':
                if i + 1 < len(self.words) and self.words[i+1].category == "qualifiers" and self.words[i+1].before_noun:
                    form = self.words[i].determiner + " " + self.words[i+1].final_text + " " + self.words[i].final_text
                    self.words[i + 1].final_text = ""
                else:    
                    form = self.words[i].determiner + " " + self.words[i].final_text

            elif self.words[i].category == 'verbs':
                if self.words[i].final_text == "":
                    self.delete = True
                form = self.reformat_movable_particle(i)
            else:
                form = self.words[i].final_text
            utterance = utterance + " " + form
        return utterance

    def reformat(self):
        utterance = self.text
        utterance = re.sub(r'\s+', ' ',utterance).strip()
        utterance = utterance.replace(" , ", ", ")
        
        utterance = utterance.replace("l' ", "l'")
        utterance = utterance.replace(" le a", " l'a")
        utterance = utterance.replace(" le e", " l'e")
        utterance = utterance.replace(" le i", " l'i")
        utterance = utterance.replace(" le o", " l'o")
        utterance = utterance.replace(" le u", " l'u")
        utterance = utterance.replace(" le y", " l'y")
        utterance = utterance.replace(" le ê", " l'ê")
        utterance = utterance.replace(" le é", " l'é")

        utterance = utterance.replace("j' ", "j'")
        utterance = utterance.replace(" je a", " j'a")
        utterance = utterance.replace(" je e", " j'e")
        utterance = utterance.replace(" je i", " j'i")
        utterance = utterance.replace(" je o", " j'o")
        utterance = utterance.replace(" je u", " j'u")
        utterance = utterance.replace(" je y", " j'y")
        utterance = utterance.replace(" je ê", " j'ê")
        utterance = utterance.replace(" je é", " j'é")

        utterance = utterance.replace("l' ", "l'")
        utterance = utterance.replace(" la a", " l'a")
        utterance = utterance.replace(" la e", " l'e")
        utterance = utterance.replace(" la i", " l'i")
        utterance = utterance.replace(" la o", " l'o")
        utterance = utterance.replace(" la u", " l'u")
        utterance = utterance.replace(" la y", " l'y")
        utterance = utterance.replace(" la ê", " l'ê")
        utterance = utterance.replace(" la é", " l'é")
        utterance = utterance.replace(" la horloge", " l'horloge")
        utterance = utterance.replace(" la histoire", " l'histoire")
        utterance = utterance.replace(" le hymne", " l'hymne")



        utterance = utterance.replace(" me a", " m'a")
        utterance = utterance.replace(" me e", " m'e")
        utterance = utterance.replace(" me i", " m'i")
        utterance = utterance.replace(" me o", " m'o")
        utterance = utterance.replace(" me u", " m'u")
        utterance = utterance.replace(" me y", " m'y")
        utterance = utterance.replace(" me ê", " m'ê")
        utterance = utterance.replace(" me é", " m'é")

        utterance = utterance.replace(" de le ", " du ")
        utterance = utterance.replace(" de les ", " des ")
        utterance = utterance.replace(" à le ", " au ")
        utterance = utterance.replace(" à les ", " aux ")

        utterance = utterance.replace(" de des ", " de ")

        utterance = utterance.replace(" de un ", " d'un ")

        utterance = utterance.replace(" de une ", " d'une ")

        utterance = utterance.replace(" de a", " d'a")

        utterance = utterance.replace(" de e", " d'e")

        utterance = utterance.replace(" de é", " d'é")

        utterance = utterance.replace(" de ê", " d'ê")

        utterance = utterance.replace(" de i", " d'i")

        utterance = utterance.replace(" de o", " d'o")

        utterance = utterance.replace(" de u", " d'u")

        #ce
        utterance = utterance.replace(" ce a", " cet a")
        utterance = utterance.replace(" ce e", " cet e")
        utterance = utterance.replace(" ce é", " cet é")
        utterance = utterance.replace(" ce i", " cet i")
        utterance = utterance.replace(" ce o", " cet o")
        utterance = utterance.replace(" ce u", " cet u")
        utterance = utterance.replace(" ce A", " cet A")
        utterance = utterance.replace(" ce E", " cet E")
        utterance = utterance.replace(" ce I", " cet I")
        utterance = utterance.replace(" ce O", " cet O")
        utterance = utterance.replace(" ce U", " cet U")
        utterance = utterance.replace(" ce hymne", " cet hymne")

        #mon
        utterance = utterance.replace(" ma a", " mon a")
        utterance = utterance.replace(" ma é", " mon é")
        utterance = utterance.replace(" ma e", " mon e")
        utterance = utterance.replace(" ma i", " mon i")
        utterance = utterance.replace(" ma u", " mon u")
        utterance = utterance.replace(" ma o", " mon o")
        utterance = utterance.replace(" ma histoire", " mon histoire")


        utterance = utterance.replace("qu'est-ce que veut dire", "qu'est-ce que ça veut dire")
        utterance = utterance.replace("qu'est-ce que veulent dire", "qu'est-ce que ça veut dire")
        utterance = utterance.replace("qu'est-ce que signifie", "qu'est-ce que ça signifie")

        utterance = utterance.replace(" que il", " qu'il")
        utterance = utterance.replace(" que elle", " qu'elle")
        utterance = utterance.replace(" que on", " qu'on")
        text = utterance
        return text

    def reformat_movable_particle(self,index):
        i = index
        new_verb_form = self.words[i].final_text + self.words[i].inversion_pronoun # Default to the current final_text + inversion pronoun if there is
        if self.words[i].attached_particle: #and self.words[i].verbal_form != 'infinitive':
            new_verb_form +=" " + self.words[i].attached_particle
            
        elif self.words[i].detached_particle:
            detached_particle = self.words[i].detached_particle
            noun_found = False
            for j in range(i + 1, len(self.words)):
                if self.words[j].category == 'nouns':
                    self.words[j].final_text += f" {detached_particle}"
                    noun_found = True
                    break

            if not noun_found:
                new_verb_form += " " + detached_particle
        
        return new_verb_form
    
    def to_dict(self):
        return {
            'text': self.text,
            'slotted_words': self.slotted_words,
            'intent':self.intent,
            'language':self.language
        }

    def fetch_slotted_words(self):
        slotted_words = {word.slot_name:word.slotted_text for word in self.words}
        return slotted_words

def create_combinations(list_of_slots, you_to_mode, register, combinations_number=None):
    # Turns the slots in dict and incomplete format into fully Slot class slots
    all_combinations = []
    slots = [Slot(slot_dict, register=register, you_to_mode=you_to_mode) for slot_dict in list_of_slots]
    words_lists = [slot.words for slot in slots]
    total_combinations = list(itertools.product(*words_lists))
    
    if combinations_number:
        # Repeat sampling until the number of combinations meets 'combinations_number'
        combinations_number = int(combinations_number)
        while len(all_combinations) < int(combinations_number):
            needed = combinations_number - len(all_combinations)
            sampled_combinations = random.sample(total_combinations, min(needed, len(total_combinations)))
            all_combinations.extend([list(map(copy.deepcopy, combination)) for combination in sampled_combinations])
    else:
        # Use all possible combinations if no limit is specified
        all_combinations = [list(map(copy.deepcopy, combination)) for combination in total_combinations]
    return all_combinations[:combinations_number] if combinations_number else all_combinations


def delete_invalid(utterances):
    seen_texts = set()
    unique_utterances = []
    for u in utterances:
        # Skip if the utterance is marked for deletion
        if u.delete:
            continue
        # Check for uniqueness based on text
        if u.text not in seen_texts:
            unique_utterances.append(u)
            seen_texts.add(u.text)
    return unique_utterances


def update_all_slotted_words(utterances_dict):
    all_slotted_words = {}

    for utterance in utterances_dict:
        # Access slotted_words directly as it's already a dictionary
        slotted_words = json.loads(utterance['slotted_words'])

        for key, value in slotted_words.items():
            # Ensure the key exists in all_slotted_words
            if key not in all_slotted_words:
                all_slotted_words[key] = []

            # Add the value to the list for this key if it hasn't been added yet
            if value not in all_slotted_words[key]:
                all_slotted_words[key].append(value)

    return all_slotted_words

def utts_to_text(utterances_dict,all_slots,number_of_utterances):
    with open("utterances.txt", "w", encoding="utf-8") as file:
        for utt in utterances_dict:
            file.write(utt['utterance'] + "\n")
        for slot, words in all_slots.items():
            words = sorted(words, key=lambda word: (-len(word), word))
            words = '|'.join(words)
            command = f"./transformer_scanner.par --dd <add DD number here> --additional_constraints '{{\"tag\": \"phase_2_clean_fr\"}}' add --slot \"<name of slot here {slot}>\" --regex \"\\b({words})\""
            file.write(command + "\n")
        file.write(str(number_of_utterances) +" utterances generated! \n")

def create_dictionary(**kwargs):
    return kwargs