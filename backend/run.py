import os

from app import create_app

app = create_app()

if __name__ == '__main__':
    # Debug mode exposes an interactive debugger, so it is opt-in: FLASK_DEBUG=1 python run.py
    app.run(
        debug=os.environ.get('FLASK_DEBUG') == '1',
        host='0.0.0.0',
        port=int(os.environ.get('PORT', 5000)),
    )
