import socket, socketserver, threading, select, os,sys,subprocess
class Relay(socketserver.BaseRequestHandler):
 def handle(self):
  with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as remote:
   remote.connect('/run/mon5/ecnu.sock')
   c=self.request
   while True:
    rd=select.select([c,remote],[],[],400)[0]
    if not rd: return
    for a in rd:
     data=a.recv(65536)
     if not data:return
     (remote if a is c else c).sendall(data)
server=socketserver.ThreadingTCPServer(('127.0.0.1',18783),Relay)
server.daemon_threads=True
threading.Thread(target=server.serve_forever,daemon=True).start()
sys.exit(subprocess.run(sys.argv[1:]).returncode)
