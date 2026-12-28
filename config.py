"""Settings used across the project."""
import os
import secrets

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "examplanner.db")

# If this is not set, a new key is made on every start and everyone has to log in again.
SECRET_KEY = os.environ.get("EXAMPLANNER_SECRET") or secrets.token_hex(16)

COLLEGE_NAME = "Sample Engineering College"
SESSIONS = {"FN": "9:30 am to 12:30 pm", "AN": "2:00 pm to 5:00 pm"}

# given to every new student account, can be changed after login
DEFAULT_PASSWORD = "student123"
