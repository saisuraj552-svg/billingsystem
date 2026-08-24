import os
import shutil
from datetime import datetime
import glob
import config

def perform_backup():
    """Creates a timestamped snapshot of the SQLite database and trims old files to preserve space."""
    try:
        if not os.path.exists(config.DATABASE_PATH):
            return False, "Database file does not exist."

        # Generate backup filename
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_filename = f"liquor_desk_{timestamp}.db"
        backup_filepath = os.path.join(config.BACKUP_DIR, backup_filename)

        # Copy SQLite file safely
        shutil.copy2(config.DATABASE_PATH, backup_filepath)

        # Clean old backups (keep latest 30 snapshots to avoid clogging low-end PC storage)
        cleanup_old_backups(limit=30)

        return True, backup_filename
    except Exception as e:
        return False, str(e)

def cleanup_old_backups(limit=30):
    """Sorts all backup files chronologically and deletes the oldest once the limit is exceeded."""
    try:
        search_pattern = os.path.join(config.BACKUP_DIR, "liquor_desk_*.db")
        backups = sorted(glob.glob(search_pattern), key=os.path.getmtime)
        
        if len(backups) > limit:
            to_delete = backups[:-limit]
            for file_path in to_delete:
                os.remove(file_path)
            return True
    except Exception:
        pass
    return False

def list_backups():
    """Lists all available backup files sorted by creation date (newest first)."""
    search_pattern = os.path.join(config.BACKUP_DIR, "liquor_desk_*.db")
    backups = sorted(glob.glob(search_pattern), key=os.path.getmtime, reverse=True)
    
    backup_list = []
    for filepath in backups:
        filename = os.path.basename(filepath)
        size_bytes = os.path.getsize(filepath)
        size_kb = round(size_bytes / 1024, 2)
        mod_time = os.path.getmtime(filepath)
        formatted_time = datetime.fromtimestamp(mod_time).strftime('%Y-%m-%d %H:%M:%S')
        
        backup_list.append({
            'filename': filename,
            'filepath': filepath,
            'size': f"{size_kb} KB",
            'time': formatted_time
        })
    return backup_list

def restore_backup(backup_filename):
    """Safely restores a specific database backup by copying it over the active database file."""
    try:
        backup_filepath = os.path.join(config.BACKUP_DIR, backup_filename)
        if not os.path.exists(backup_filepath):
            return False, "Backup file not found."

        # Create a pre-restore safety backup just in case
        safety_name = f"pre_restore_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        safety_path = os.path.join(config.BACKUP_DIR, safety_name)
        if os.path.exists(config.DATABASE_PATH):
            shutil.copy2(config.DATABASE_PATH, safety_path)

        # Overwrite active database file
        # Note: In a production environment, ensure Flask db connections are closed or app is idle.
        shutil.copy2(backup_filepath, config.DATABASE_PATH)
        return True, "Database restored successfully. Active session re-aligned."
    except Exception as e:
        return False, str(e)
