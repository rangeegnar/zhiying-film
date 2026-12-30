"""Private network namespace. No Windows or WSL web ports inside the engine."""
import threading,select,socket,socketserver,subprocess,sys,os
class Forward(socketserver.BaseRequestHandler):
    def handle(self):
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as dest:
            dest.connect(('127.0.0.1',30791))
            a,b=self.request,dest
            try:
                while True:
                    for s in select.select([a,b],[],[],1800)[0]:
                        data=s.recv(65536)
                        if not data:return
                        (b if s is a else a).sendall(data)
            except OSError:pass
class Unix(socketserver.ThreadingUnixStreamServer):
    daemon_threads=True
    def handle_error(self,*args):pass
server=Unix('/run/bridge/desktop.sock',Forward)
threading.Thread(target=server.serve_forever,daemon=True).start()
# The same isolated OpenMontage provider transport used by the existing plugins.
sys.exit(subprocess.call(['/usr/bin/python3','-I','-B','/opt/client.py','/bin/bash','/opt/zhiying/inside.sh']))
