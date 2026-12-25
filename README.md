# RepDesk-MVP
Open three PowerShell windows and run one block in each.

1. API
cd D:\RepDesk-MVP\backend
.\.venv\Scripts\python -m app.main

2. Worker (messages, reminders, invoices)
cd D:\RepDesk-MVP\backend
.\.venv\Scripts\python -m app.worker

3. Web app
cd D:\RepDesk-MVP\frontend
npm run dev

Then open http://localhost:3000. Press Ctrl+C in a window to stop that part.