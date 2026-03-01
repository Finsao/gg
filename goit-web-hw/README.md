# Simple Web App (HTTP + UDP)

## Run
```bash
python main.py
```
- HTTP server: http://localhost:3000
- UDP socket server: 127.0.0.1:5000

## Routes
- `/` -> index.html
- `/message` -> message.html
- static: `/static/style.css`, `/static/logo.png`

## Storage
Messages are saved to `storage/data.json` with timestamp keys.
