import os
import sys

# Base directory of the application
if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Database configuration
DATABASE_DIR = os.path.join(BASE_DIR, 'database')
DATABASE_PATH = os.path.join(DATABASE_DIR, 'liquor_desk.db')

# Backup configuration
BACKUP_DIR = os.path.join(BASE_DIR, 'backups')

# Flask Configuration
SECRET_KEY = 'liquordesksupersecretposkey'

# Low stock alert defaults
DEFAULT_LOW_STOCK_THRESHOLD = 10

# Create required directories if they don't exist
os.makedirs(DATABASE_DIR, exist_ok=True)
os.makedirs(BACKUP_DIR, exist_ok=True)
