from docx import Document
import database

async def parse_docx_and_save(file_path, subject_id):
    doc = Document(file_path)
    current_question = None
    correct_answer = None
    wrong_answers = []

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text: continue

        if text.startswith('?'):
            if current_question and correct_answer and (len(wrong_answers) > 0):
                await database.add_question(subject_id, current_question, correct_answer, wrong_answers)
            current_question = text[1:].strip()
            correct_answer = None
            wrong_answers = []
        elif text.startswith('+'):
            correct_answer = text[1:].strip()
        elif text.startswith('='):
            wrong_answers.append(text[1:].strip())

    if current_question and correct_answer and (len(wrong_answers) > 0):
        await database.add_question(subject_id, current_question, correct_answer, wrong_answers)
    return True
