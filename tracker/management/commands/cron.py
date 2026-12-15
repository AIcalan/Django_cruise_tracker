from django.core.management import call_command

def sqlbackup_job():
    # Your task logic (e.g., database cleanup, sending emails)
    # print("python manage.py dbbackup")
    try:
        call_command('dbbackup')
    except:
        pass
    

def mediabackup_job():
    try:
        call_command('mediabackup')
    except:
        pass
    
def sqlbackup_clean():
    try:
        call_command("dbbackup", clean=True)
    except:
        pass
    
def mediabackup_clean():
    try:
        call_command("mediabackup", clean=True)
    except:
        pass
    

