"""
Serveur HTTP simple pour tester les interfaces utilisateur.
"""
import http.server
import socketserver
import os
from pathlib import Path
import webbrowser
import threading
import time

# Définir le répertoire racine du serveur
ROOT_DIR = Path(__file__).resolve().parent
os.chdir(ROOT_DIR / "app")

PORT = 8000

# Gestionnaire de requêtes personnalisé
class CustomHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        # Rediriger la racine vers la page de démo
        if self.path == '/':
            self.path = '/templates/demo_index.html'
        elif self.path == '/enseignant/presences':
            self.path = '/templates/enseignant/presences.html'
        elif self.path == '/directeur-discipline/dashboard':
            self.path = '/templates/directeur_discipline/dashboard.html'
        elif self.path == '/parent/absences':
            self.path = '/templates/parent/absences.html'
        
        # Traiter normalement la requête
        return http.server.SimpleHTTPRequestHandler.do_GET(self)

# Créer et démarrer le serveur
Handler = CustomHandler
httpd = socketserver.TCPServer(("", PORT), Handler)

print(f"Serveur démarré sur le port {PORT}")
print(f"Ouvrez votre navigateur à l'adresse: http://localhost:{PORT}")

# Ouvrir automatiquement le navigateur après un court délai
def open_browser():
    time.sleep(1)
    webbrowser.open(f'http://localhost:{PORT}')

threading.Thread(target=open_browser).start()

# Démarrer le serveur
httpd.serve_forever()
