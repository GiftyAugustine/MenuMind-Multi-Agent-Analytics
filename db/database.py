"""One place that knows how to connect to PostgreSQL."""
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine

load_dotenv()  # reads the .env file in the project folder

DATABASE_URL = os.environ["DATABASE_URL"]
engine = create_engine(DATABASE_URL)
