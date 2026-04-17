import http.server
import socketserver
import threading
import webbrowser
import time
import os
import sys
import subprocess
from pathlib import Path

FRONTEND_PORT = 8080
BACKEND_PORT = 8000

def find_free_port(start_port):
    import socket
    port = start_port
    while port < start_port + 100:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(('', port))
                return port
        except OSError:
            port += 1
    return start_port

def start_backend():
    try:
        import uvicorn
        from NeurSQL.api.app import app
        uvicorn.run(app, host="127.0.0.1", port=BACKEND_PORT, log_level="info")
    except ImportError:
        try:
            subprocess.run([
                sys.executable, "-m", "uvicorn", 
                "NeurSQL.api.app:app", 
                "--host", "127.0.0.1", 
                "--port", str(BACKEND_PORT)
            ])
        except Exception as e:
            print(f"����: �޷������˷��� - {e}")
            sys.exit(1)

def start_frontend(port):
    frontend_dir = Path(__file__).parent
    
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(frontend_dir), **kwargs)
        
        def end_headers(self):
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type')
            super().end_headers()
        
        def do_OPTIONS(self):
            self.send_response(200)
            self.end_headers()
        
        def log_message(self, format, *args):
            pass
    
    with socketserver.TCPServer(("", port), Handler) as httpd:
        print(f"ǰ�˷���������: http://localhost:{port}")
        httpd.serve_forever()

def main():
    print("=" * 50)
    print("NeurSQL Web UI �����...")
    print("=" * 50)
    
    frontend_port = find_free_port(FRONTEND_PORT)
    
    backend_thread = threading.Thread(target=start_backend, daemon=True)
    backend_thread.start()
    
    time.sleep(2)
    
    print(f"\n��� API ��ַ: http://localhost:{BACKEND_PORT}")
    print(f"ǰ��ҳ���ַ: http://localhost:{frontend_port}")
    print("\n�� Ctrl+C ֹͣ����...")
    
    webbrowser.open(f"http://localhost:{frontend_port}")
    
    try:
        start_frontend(frontend_port)
    except KeyboardInterrupt:
        print("\n������ֹͣ")
        sys.exit(0)
    except OSError as e:
        if "10048" in str(e) or "ֻ����ʹ��һ��" in str(e):
            print(f"\n�˿� {frontend_port} �ѱ�ռ�ã���ر�ռ�øö˿ڵĳ��������")
            print("�����ֶ��޸� server.py �е� FRONTEND_PORT ֵ")
        else:
            print(f"\n���ʧ��: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
