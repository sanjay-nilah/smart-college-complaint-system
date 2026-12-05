# Smart College Complaint & Maintenance Management System

A web application where students and staff report college problems (classroom equipment,
electrical, internet, water, etc.), and admins assign departments, update the status and
mark complaints as resolved. The customer gets an email when a complaint is resolved.

## Technology
- Frontend: HTML, CSS, JavaScript, Bootstrap
- Backend: Python, Flask
- Database: MySQL
- Tools: VS Code, Git, GitHub

## Features
- Register, login and logout (passwords are hashed)
- Submit complaints with details and a photo
- Track complaint status (Pending, Assigned, In Progress, Resolved)
- Admin: assign department, update status, one-click "Mark Resolved" with confirmation
- Email notification to the customer when resolved
- Reports by status and department

## How to run

1. Install Python 3 and XAMPP (or any MySQL server). Start MySQL.
2. Create the database: open phpMyAdmin, go to the SQL tab, paste the content of `database.sql`, click Go.
3. Open a terminal in the project folder and run:

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

4. (Optional, for email) Copy `email_config.example.py` to `email_config.py` and fill in your Gmail and App Password.
5. Start the app:

```
python app.py
```

6. Open http://127.0.0.1:5000

On Windows you can also double-click `setup.bat` once, then `run.bat` every time.

## Make an admin
Register normally, then run in phpMyAdmin:

```
UPDATE users SET role = 'admin' WHERE email = 'your@email.com';
```

Log out and log in again.

## Database settings
By default the app connects to MySQL on localhost, user `root`, empty password (XAMPP default).
To change them, set the environment variables `DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`.
