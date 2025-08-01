# Melville - Annotated Utterance Generator for Machine Learning applications
#### Video Demo:  https://youtu.be/KiiqVykr8Kw
#### Description:
##### Domain:
Linguistics

##### Purpose:
This project aims to automate the generation of annotated textual utterances (utterances are user queries adressed to a smart device). The generated utterances are labeled with an intent (ex:"START_MUSIC") and predefined tokenized entities (e.g.:"MUSIC_TITLE"). They can then be provided to a ML model in order to train it to identify user intents and tokens of similar but non-identical utterances with a high level of accuracy.

##### Output format and specifications:
The generated utterances must follow the following requirements:
1) be formed deterministically (i.e. without calling an LLM api) by combining sentences components together in order to get a predictable result and a high level of syntactical, lexical and semantical variation
2) be grammatically accurate. In particular, word order must be systematically correct (e.g.: in English, the preposition "off" in "turn off" can be detached from the verbal component if it is followed by an object "turn the music off"). For romance languages, verbs must be conjugated based on their subject, adjectives must agree in gender and number with the noun they describe.
3) be semantically accurate, correspond to the intent they are labeled with and be at the level of naturalness of a native speaker of the language

The generated utterances form a list which can be downloaded in an excel file or in the json format.

##### How it works:
A database formed of tables mapping tokens to a list of words and their characteristics (and their other morphological variations, such as conjugated forms) must be manually populated in first place. 
The UI allows the user to combine different tokens to form a structure. E.g.: [yesnoquestions] [play] [recommended] [music]. Some tokens can be parameterized using a dedicated tab on the side of the interface (e.g.: limit a noun to a certain type of determiner, force a certain tense for a verbal token). The script then creates all possible combinations of words corresponding to these tokens. The number of combinations can be limited by the user in order to avoid unnecessary high volume of nearly identical utterances. Those combinations form a Python list of Word objects (defined in a Word class). Each unique combination forms one utterance. Word objects which need to change morphologically in the sentence are then modified based on grammatical rules (E.g.: In a French utterance, an adjective object will match its corresponding noun object's gender and number attribute in order to agree with it). Once each word has acquired its final form, they are all combined to form an Utterance Python object which contains the final textual sentence. A reformatter operates modifications where needed (E.g.: elisions needed in French between le + vowel, le avion -> l'avion)
Once the utterances are generated, a regex-based CRUD interface allows the user to filter the utterances and remove the ones he doesn't need, before downloading them or uploading them to a final table.

##### Specifications:
The webapp currently works to generate French utterances only

#### How to run:
1) open a terminal and move to the folder UTTGENERATOR_CS50
2) run the following command : flask run
3) find usage instructions in the How to use section of the webapp

#### Tools:
SQL
PYTHON
JAVASCRIPT
HTML
FLASK
REGEX

#### Notes:
I used the help of an LLM to assist me with some of the javascript functions in order to focus on the back-end algorithmic and linguistic component of the project.