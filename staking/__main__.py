"""python -m staking  →  servidor de desarrollo en http://localhost:5050"""
import os

from .app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5050)), debug=bool(os.environ.get("DEBUG")))
