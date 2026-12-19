#!/usr/bin/env python3
# ============================================================
# KAI 5.0 - Integrated KAI 3.0 + KAI 4.0 foundation
# Android / Pydroid 3 / Offline-first / Zero-cost core
# ============================================================
#
# Preserved KAI 3.0:
# - Greeting and basic conversation
# - Name recognition
# - Temporary session memory and recall
# - Safe math calculator
# - Error handling
# - Built-in knowledge answers
#
# Preserved KAI 4.0:
# - Persistent JSON memory
# - Teach / retrieve custom knowledge
# - Lightweight Naive Bayes intent classifier
# - Science and programming knowledge responses
# - Optional local GGUF language-model integration
# - Offline-first operation
#
# Safety:
# - Never uses eval(), exec(), shell commands, or arbitrary code execution.
# - Calculator accepts only an allow-list of AST operations.
# - User-taught content is stored as text, not executed.
#
# Optional LLM:
# - Put a compatible GGUF model at ./model.gguf
# - Install a compatible llama-cpp-python build if available for your device.
# - If unavailable, all non-LLM features still work in retrieval mode.
# ============================================================

from __future__ import annotations

import ast
import json
import math
import os
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "kai_data.json"
MODEL_PATH = BASE_DIR / "model.gguf"

MAX_HISTORY = 30
MAX_MEMORIES = 500
MAX_KNOWLEDGE = 1000
MAX_SESSION_MEMORIES = 100

DEFAULT_DATA = {
    "profile": {"name": ""},
    "memories": [],
    "knowledge": [],
    "history": [],
    "training": [
        ["hello", "greeting"], ["hi", "greeting"],
        ["hey kai", "greeting"], ["good morning", "greeting"],
        ["what is your name", "identity"], ["who are you", "identity"],
        ["thank you", "thanks"], ["thanks kai", "thanks"],
        ["bye", "goodbye"], ["goodbye", "goodbye"],
        ["what can you do", "capabilities"],
        ["how are you", "smalltalk"],
    ],
}

STOP_WORDS = {
    "a", "an", "the", "is", "are", "was", "were", "what", "who",
    "how", "why", "when", "where", "of", "to", "in", "on", "for",
    "and", "or", "do", "does", "did", "can", "could", "would",
    "please", "tell", "me", "about", "explain", "define", "kai",
    "this", "that", "it", "be", "with", "from", "my", "your"
}


def timestamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def normalize(text):
    return re.sub(r"\s+", " ", str(text)).strip()


def words(text):
    found = re.findall(r"[a-zA-Z0-9_']+", str(text).lower())
    return [w for w in found if w not in STOP_WORDS and len(w) > 1]


def fresh_default():
    # Avoid sharing mutable nested objects.
    return json.loads(json.dumps(DEFAULT_DATA))


def load_data():
    if not DATA_PATH.exists():
        data = fresh_default()
        save_data(data)
        return data
    try:
        with DATA_PATH.open("r", encoding="utf-8") as file:
            data = json.load(file)
        defaults = fresh_default()
        for key, value in defaults.items():
            if key not in data:
                data[key] = value
        if not isinstance(data.get("profile"), dict):
            data["profile"] = {"name": ""}
        data["profile"].setdefault("name", "")
        return data
    except (OSError, json.JSONDecodeError, TypeError) as error:
        print("[KAI] Memory file issue:", error)
        print("[KAI] Starting with fresh memory. The old file is not intentionally deleted.")
        return fresh_default()


def save_data(data):
    temporary = DATA_PATH.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
    temporary.replace(DATA_PATH)


DATA = load_data()

# Temporary memory exists only while this program is running.
SESSION_MEMORY = {}
LAST_TOPIC = ""
LAST_ANSWER = ""


# ---------------- SAFE CALCULATOR ----------------

SAFE_FUNCTIONS = {
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log,
    "log10": math.log10,
    "abs": abs,
    "round": round,
    "floor": math.floor,
    "ceil": math.ceil,
}
SAFE_CONSTANTS = {"pi": math.pi, "e": math.e}
SAFE_BINARY = {
    ast.Add: lambda x, y: x + y,
    ast.Sub: lambda x, y: x - y,
    ast.Mult: lambda x, y: x * y,
    ast.Div: lambda x, y: x / y,
    ast.Pow: lambda x, y: x ** y,
    ast.Mod: lambda x, y: x % y,
    ast.FloorDiv: lambda x, y: x // y,
}
SAFE_UNARY = {
    ast.UAdd: lambda x: +x,
    ast.USub: lambda x: -x,
}


def calculate(expression):
    expression = normalize(expression).replace("^", "**")
    if not expression or len(expression) > 180:
        raise ValueError("Enter a valid expression under 180 characters.")

    tree = ast.parse(expression, mode="eval")

    def visit(node, depth=0):
        if depth > 20:
            raise ValueError("Expression is too complex.")

        if isinstance(node, ast.Expression):
            return visit(node.body, depth + 1)

        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value

        if isinstance(node, ast.Name):
            if node.id in SAFE_CONSTANTS:
                return SAFE_CONSTANTS[node.id]
            raise ValueError("Unknown constant: " + node.id)

        if isinstance(node, ast.BinOp) and type(node.op) in SAFE_BINARY:
            left = visit(node.left, depth + 1)
            right = visit(node.right, depth + 1)
            if isinstance(node.op, ast.Pow) and abs(right) > 50:
                raise ValueError("Exponent is too large.")
            result = SAFE_BINARY[type(node.op)](left, right)
            if isinstance(result, complex) or abs(result) > 1e100:
                raise ValueError("Result is outside the supported range.")
            return result

        if isinstance(node, ast.UnaryOp) and type(node.op) in SAFE_UNARY:
            return SAFE_UNARY[type(node.op)](visit(node.operand, depth + 1))

        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            function_name = node.func.id
            if function_name not in SAFE_FUNCTIONS or node.keywords:
                raise ValueError("That function is not allowed.")
            if len(node.args) > 3:
                raise ValueError("Too many function arguments.")
            args = [visit(arg, depth + 1) for arg in node.args]
            return SAFE_FUNCTIONS[function_name](*args)

        raise ValueError("Only approved arithmetic and math functions are allowed.")

    result = visit(tree)
    if isinstance(result, float) and not math.isfinite(result):
        raise ValueError("The result is not finite.")
    return result


# ---------------- INTENT CLASSIFIER ----------------

class NaiveBayes:
    def __init__(self, training_rows):
        self.labels = Counter()
        self.word_counts = defaultdict(Counter)
        self.vocabulary = set()
        self.total = 0

        for sentence, label in training_rows:
            terms = words(sentence)
            self.labels[label] += 1
            self.word_counts[label].update(terms)
            self.vocabulary.update(terms)
            self.total += 1

    def predict(self, sentence):
        if not self.total:
            return "unknown"

        terms = words(sentence)
        vocab_size = max(1, len(self.vocabulary))
        winner, highest = "unknown", float("-inf")

        for label, count in self.labels.items():
            score = math.log(count / self.total)
            total_words = sum(self.word_counts[label].values())

            for term in terms:
                term_count = self.word_counts[label][term]
                score += math.log(
                    (term_count + 1) / (total_words + vocab_size)
                )

            if score > highest:
                winner, highest = label, score

        return winner


CLASSIFIER = NaiveBayes(DATA.get("training", []))


# ---------------- KNOWLEDGE BASE ----------------

BUILTIN_KNOWLEDGE = [
    # Biology
    ("what is photosynthesis",
     "Photosynthesis is the process by which green plants use light energy to make carbohydrates from carbon dioxide and water, releasing oxygen."),
    ("what is a cell",
     "A cell is the basic structural and functional unit of life."),
    ("what is mitochondria",
     "Mitochondria are membrane-bound organelles involved in aerobic respiration and ATP production."),
    ("what is atp",
     "ATP, or adenosine triphosphate, is a molecule that transfers usable energy in cells."),
    ("what is osmosis",
     "Osmosis is the movement of solvent molecules through a selectively permeable membrane down their water-potential gradient."),
    ("what is transpiration",
     "Transpiration is the loss of water vapour from the aerial parts of a plant, mainly through stomata."),
    ("what is dna",
     "DNA is deoxyribonucleic acid, the molecule that stores hereditary information in most organisms."),
    ("what is mitosis",
     "Mitosis is nuclear division that usually produces two genetically similar daughter nuclei."),
    ("what is meiosis",
     "Meiosis is a type of cell division that reduces chromosome number by half and produces haploid cells."),

    # Physics
    ("what is force",
     "Force is an interaction that can change or tend to change an object's motion or shape. Its SI unit is the newton (N)."),
    ("what is newton second law",
     "Newton's second law states that net force equals the rate of change of momentum. For constant mass, F = ma."),
    ("what is velocity",
     "Velocity is the rate of change of displacement with time. It is a vector quantity."),
    ("what is acceleration",
     "Acceleration is the rate of change of velocity with time. Its SI unit is m/s^2."),
    ("what is work in physics",
     "For a constant force, work is W = F s cos(theta), where theta is the angle between force and displacement."),
    ("what is kinetic energy",
     "For an object of mass m moving at speed v, kinetic energy is K = 1/2 mv^2."),
    ("what is momentum",
     "Linear momentum is the product of mass and velocity: p = mv."),

    # Chemistry
    ("what is an atom",
     "An atom is the smallest unit of an element that retains the chemical identity of that element."),
    ("what is a molecule",
     "A molecule is an electrically neutral group of two or more atoms held together by chemical bonds."),
    ("what is a mole",
     "One mole contains exactly 6.02214076 x 10^23 specified elementary entities."),
    ("what is oxidation",
     "Oxidation can be described as loss of electrons or an increase in oxidation number."),
    ("what is reduction",
     "Reduction can be described as gain of electrons or a decrease in oxidation number."),

    # Programming
    ("what is python programming",
     "Python is a high-level, general-purpose programming language known for readable syntax."),
    ("what is a variable in programming",
     "A variable is a named reference used to store or refer to a value in a program."),
    ("what is a function in python",
     "A function is a reusable block of code. In Python, it is commonly defined with the def keyword."),
    ("what is a loop in python",
     "A loop repeats a block of code. Python provides for loops and while loops."),
    ("what is a list in python",
     "A Python list is an ordered, mutable collection, written using square brackets."),
    ("what is a dictionary in python",
     "A Python dictionary stores key-value pairs and is written using braces."),
    ("what is an if statement",
     "An if statement runs a block when its condition is true. It can be combined with elif and else."),
]


def similarity(first, second):
    a, b = set(words(first)), set(words(second))
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def find_knowledge(question):
    entries = [{"q": q, "a": a} for q, a in BUILTIN_KNOWLEDGE]
    entries.extend(DATA.get("knowledge", []))

    best_entry = None
    best_score = 0.0

    for entry in entries:
        question_score = similarity(question, entry.get("q", ""))
        answer_score = similarity(question, entry.get("a", "")) * 0.35
        score = max(question_score, answer_score)

        if score > best_score:
            best_score = score
            best_entry = entry

    if best_entry and best_score >= 0.16:
        return best_entry.get("a")
    return None


# ---------------- MEMORY ----------------

def remember_permanently(key, value):
    key, value = normalize(key), normalize(value)
    if not key or not value:
        return "Use: remember: topic | information"

    memories = DATA.setdefault("memories", [])

    for item in memories:
        if item.get("key", "").lower() == key.lower():
            item["value"] = value
            item["updated"] = timestamp()
            save_data(DATA)
            return "Updated permanent memory."

    memories.append({
        "key": key,
        "value": value,
        "created": timestamp()
    })
    DATA["memories"] = memories[-MAX_MEMORIES:]
    save_data(DATA)
    return "Saved in permanent memory on this device."


def remember_temporarily(key, value):
    key, value = normalize(key), normalize(value)
    if not key or not value:
        return "Use: temp: topic | information"

    SESSION_MEMORY[key.lower()] = {
        "key": key,
        "value": value,
        "created": timestamp()
    }

    while len(SESSION_MEMORY) > MAX_SESSION_MEMORIES:
        oldest = next(iter(SESSION_MEMORY))
        del SESSION_MEMORY[oldest]

    return "Saved for this session only. It will disappear when KAI closes."


def recall_memories():
    output = []

    if SESSION_MEMORY:
        output.append("TEMPORARY SESSION MEMORY:")
        for item in SESSION_MEMORY.values():
            output.append("- " + item["key"] + ": " + item["value"])

    if DATA.get("memories"):
        output.append("PERMANENT MEMORY:")
        for item in DATA["memories"][-40:]:
            output.append("- " + item["key"] + ": " + item["value"])

    if not output:
        return "No memories saved yet."

    return "\n".join(output)


def search_memory(question):
    candidates = []

    for item in SESSION_MEMORY.values():
        candidates.append((item, similarity(question, item["key"])))

    for item in DATA.get("memories", []):
        candidates.append((item, similarity(question, item["key"])))

    if not candidates:
        return None

    item, score = max(candidates, key=lambda pair: pair[1])
    if score >= 0.30:
        return item.get("value")
    return None


# ---------------- TEACHING ----------------

def teach_knowledge(question, answer):
    question, answer = normalize(question), normalize(answer)

    if not question or not answer:
        return "Use: teach: question | correct answer"

    knowledge = DATA.setdefault("knowledge", [])

    for item in knowledge:
        if item.get("q", "").lower() == question.lower():
            item["a"] = answer
            item["updated"] = timestamp()
            save_data(DATA)
            return "Updated that knowledge."

    knowledge.append({
        "q": question,
        "a": answer,
        "created": timestamp()
    })
    DATA["knowledge"] = knowledge[-MAX_KNOWLEDGE:]
    DATA.setdefault("training", []).append([question, "knowledge"])
    save_data(DATA)

    global CLASSIFIER
    CLASSIFIER = NaiveBayes(DATA["training"])
    return "Learned and saved. I can retrieve this answer in future sessions."


# ---------------- OPTIONAL LOCAL GENERATIVE MODEL ----------------

class LocalLanguageModel:
    def __init__(self):
        self.model = None
        self.status = "Not loaded."

        try:
            from llama_cpp import Llama
            if not MODEL_PATH.exists():
                self.status = "model.gguf not found. Retrieval mode is active."
                return

            self.model = Llama(
                model_path=str(MODEL_PATH),
                n_ctx=2048,
                n_threads=max(2, min(4, os.cpu_count() or 2)),
                verbose=False
            )
            self.status = "Local GGUF model loaded."
        except Exception as error:
            self.status = "Local model unavailable: " + str(error)

    def reply(self, user_message):
        if self.model is None:
            return None

        recent = DATA.get("history", [])[-5:]
        transcript = "\n".join(
            "User: " + item["user"] + "\nKAI: " + item["kai"]
            for item in recent
        )

        memory_lines = [
            item["key"] + ": " + item["value"]
            for item in DATA.get("memories", [])[-10:]
        ]

        prompt = (
            "You are KAI, an honest, helpful offline assistant. "
            "Speak naturally and clearly. Do not invent facts. "
            "If uncertain, say you are uncertain.\n"
            "Saved memory:\n" + ("\n".join(memory_lines) or "None") + "\n"
            "Recent conversation:\n" + (transcript or "None") + "\n"
            "User: " + user_message + "\nKAI:"
        )

        try:
            result = self.model(
                prompt,
                max_tokens=220,
                temperature=0.65,
                top_p=0.9,
                stop=["\nUser:", "\nKAI:"]
            )
            answer = result["choices"][0]["text"].strip()
            return answer if answer else None
        except Exception as error:
            print("[KAI] Model response error:", error)
            return None


print("[KAI] Initializing offline systems...")
LLM = LocalLanguageModel()
print("[KAI]", LLM.status)


# ---------------- RESPONSE ENGINE ----------------

def save_history(user_text, answer):
    DATA.setdefault("history", []).append({
        "time": timestamp(),
        "user": user_text,
        "kai": answer
    })
    DATA["history"] = DATA["history"][-MAX_HISTORY:]
    save_data(DATA)


def command(text):
    global CLASSIFIER

    low = text.lower().strip()

    if low in ("help", "/help", "commands"):
        return (
            "KAI COMMANDS\n"
            "help - show commands\n"
            "my name is: name - save your name\n"
            "remember: topic | information - permanent memory\n"
            "temp: topic | information - temporary memory\n"
            "recall - show saved memories\n"
            "teach: question | answer - teach knowledge\n"
            "calculate: expression - safe calculator\n"
            "history - recent conversation\n"
            "model status - local model status\n"
            "clear session - clear temporary memory\n"
            "exit - close KAI"
        )

    if low.startswith("my name is:"):
        name = normalize(text.split(":", 1)[1])
        if not name:
            return "Please enter a name."
        DATA.setdefault("profile", {})["name"] = name
        save_data(DATA)
        return "Name saved. I will recognize you as " + name + "."

    if low.startswith("remember:"):
        payload = text.split(":", 1)[1]
        if "|" not in payload:
            return "Use: remember: topic | information"
        key, value = payload.split("|", 1)
        return remember_permanently(key, value)

    if low.startswith("temp:"):
        payload = text.split(":", 1)[1]
        if "|" not in payload:
            return "Use: temp: topic | information"
        key, value = payload.split("|", 1)
        return remember_temporarily(key, value)

    if low == "recall":
        return recall_memories()

    if low == "clear session":
        SESSION_MEMORY.clear()
        return "Temporary session memory cleared. Permanent memory was not changed."

    if low.startswith("teach:"):
        payload = text.split(":", 1)[1]
        if "|" not in payload:
            return "Use: teach: question | correct answer"
        question, answer = payload.split("|", 1)
        return teach_knowledge(question, answer)

    if low.startswith("calculate:"):
        expression = text.split(":", 1)[1]
        try:
            return "Result: " + str(calculate(expression))
        except Exception as error:
            return "Calculation error: " + str(error)

    if low == "history":
        history = DATA.get("history", [])[-10:]
        if not history:
            return "No saved conversation history."
        return "\n".join(
            "You: " + item["user"] + "\nKAI: " + item["kai"]
            for item in history
        )

    if low == "model status":
        return LLM.status

    return None


def respond(user_text):
    global LAST_TOPIC, LAST_ANSWER

    user_text = normalize(user_text)
    if not user_text:
        return "Enter a message."

    command_answer = command(user_text)
    if command_answer is not None:
        return command_answer

    intent = CLASSIFIER.predict(user_text)
    name = DATA.get("profile", {}).get("name", "")

    if intent == "greeting":
        return ("Hello, " + name + ". What would you like to work on?"
                if name else "Hello. What would you like to work on?")

    if intent == "identity":
        return "I am KAI, your offline-first personal assistant."

    if intent == "thanks":
        return "You're welcome."

    if intent == "goodbye":
        return "Goodbye. Permanent memory is saved on this device."

    if intent == "capabilities":
        return (
            "I can chat, recognize your saved name, remember information, "
            "retrieve and learn knowledge, answer built-in science and "
            "programming questions, and calculate approved math expressions. "
            "A compatible local language model adds open-ended generation."
        )

    if intent == "smalltalk":
        return "I'm running normally. What are you working on?"

    # First, retrieve relevant saved memory.
    remembered = search_memory(user_text)
    if remembered:
        return "I remember this: " + remembered

    # Built-in and user-taught factual knowledge.
    knowledge = find_knowledge(user_text)
    if knowledge:
        LAST_TOPIC = user_text
        LAST_ANSWER = knowledge
        return knowledge

    # A short follow-up can use the previous topic as context.
    followup_starters = (
        "why", "how", "explain more", "tell me more",
        "what about", "and", "give example", "example"
    )
    if LAST_TOPIC and user_text.lower().startswith(followup_starters):
        contextual_question = LAST_TOPIC + " " + user_text
        contextual_answer = find_knowledge(contextual_question)
        if contextual_answer:
            LAST_ANSWER = contextual_answer
            return contextual_answer

    # Genuine generative response if a local GGUF model is installed.
    generated = LLM.reply(user_text)
    if generated:
        LAST_TOPIC = user_text
        LAST_ANSWER = generated
        return generated

    # Retrieval fallback: never pretend this is generative AI.
    return (
        "I don't have a reliable stored answer for that yet. "
        "You can teach me using:\n"
        "teach: your question | correct answer\n"
        "For open-ended conversation, a compatible local GGUF model is required."
    )


# ---------------- MAIN APP ----------------

def main():
    print("\n" + "=" * 52)
    print("                    KAI 5.0")
    print("        KAI 3.0 + KAI 4.0 INTEGRATED CORE")
    print("=" * 52)
    print("Offline-first assistant | Type help for commands.")
    print("Type exit to close.\n")

    saved_name = DATA.get("profile", {}).get("name", "")
    if saved_name:
        print("KAI: Welcome back, " + saved_name + ".\n")
    else:
        print("KAI: Hello. I am ready.\n")

    while True:
        try:
            user_text = input("You: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nKAI: Session ended. Saving memory.")
            break

        if user_text.lower() in ("exit", "quit", "close"):
            print("KAI: Goodbye. Permanent memory saved.")
            break

        try:
            answer = respond(user_text)
        except Exception as error:
            # Prevent a single bad input from crashing the conversation.
            answer = "I encountered an unexpected error: " + str(error)
            print("[KAI DEBUG]", repr(error))

        print("\nKAI:", answer, "\n")

        try:
            save_history(user_text, answer)
        except Exception as error:
            print("[KAI] Could not save history:", error)


if __name__ == "__main__":
    main()
