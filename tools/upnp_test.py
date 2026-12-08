"""UPnP IGD test (stdlib only): discover the router, read its external IP, add a TEMPORARY UDP mapping
on a test port to this PC, read it back, then delete it. Prints each step."""
import socket, re, urllib.request, urllib.parse, sys
MS = ("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\nMX: 2\r\n"
      "ST: urn:schemas-upnp-org:device:InternetGatewayDevice:1\r\n\r\n")
import subprocess
gw = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-NetRoute -DestinationPrefix 0.0.0.0/0 | Sort RouteMetric | Select -First 1).NextHop"], capture_output=True, text=True).stdout.strip()
t = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); t.connect((gw, 80)); lan_ip = t.getsockname()[0]; t.close()
# bind to the LAN adapter (this PC also has virtual adapters) and ask the router directly as well as by multicast
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP); s.settimeout(4); s.bind((lan_ip, 0))
s.sendto(MS.encode(), (gw, 1900)); s.sendto(MS.encode(), ("239.255.255.250", 1900))
locs = set()
try:
    while True:
        data, addr = s.recvfrom(4096)
        m = re.search(r"(?im)^location:\s*(\S+)", data.decode(errors="replace"))
        if m: locs.add(m.group(1)); print("SSDP reply from", addr[0], "->", m.group(1))
except socket.timeout:
    pass
if not locs:
    print("RESULT: no UPnP gateway answered (UPnP is off on the router, or blocked)"); sys.exit(1)
loc = sorted(locs)[0]
xml = urllib.request.urlopen(loc, timeout=5).read().decode(errors="replace")
mm = re.search(r"<modelName>(.*?)</modelName>", xml); print("router model:", mm.group(1) if mm else "?")
svc = None
for st in ("WANIPConnection:2", "WANIPConnection:1", "WANPPPConnection:1"):
    m = re.search(r"<serviceType>(urn:schemas-upnp-org:service:%s)</serviceType>.*?<controlURL>(.*?)</controlURL>" % st, xml, re.S)
    if m: svc = (m.group(1), urllib.parse.urljoin(loc, m.group(2))); break
if not svc: print("RESULT: gateway found but no WANIP/PPP connection service"); sys.exit(1)
def soap(action, args=""):
    body = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body><u:%s xmlns:u="%s">%s</u:%s></s:Body></s:Envelope>'
            % (action, svc[0], args, action))
    req = urllib.request.Request(svc[1], body.encode(), {"Content-Type": 'text/xml; charset="utf-8"', "SOAPAction": '"%s#%s"' % (svc[0], action)})
    try: return 200, urllib.request.urlopen(req, timeout=5).read().decode(errors="replace")
    except urllib.error.HTTPError as e: return e.code, e.read().decode(errors="replace")
c, r = soap("GetExternalIPAddress")
ip = re.search(r"<NewExternalIPAddress>(.*?)</", r)
print("external IP query:", c, "->", "(received, not shown)" if ip and ip.group(1) else r[:200])
me = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); me.connect(("8.8.8.8", 80)); lan = me.getsockname()[0]; me.close()
PORT = 47999
args = ("<NewRemoteHost></NewRemoteHost><NewExternalPort>%d</NewExternalPort><NewProtocol>UDP</NewProtocol>"
        "<NewInternalPort>%d</NewInternalPort><NewInternalClient>%s</NewInternalClient><NewEnabled>1</NewEnabled>"
        "<NewPortMappingDescription>LSW2 UPnP test (temporary)</NewPortMappingDescription><NewLeaseDuration>120</NewLeaseDuration>") % (PORT, PORT, lan)
c, r = soap("AddPortMapping", args); print("add test mapping UDP %d -> %s: HTTP %d %s" % (PORT, lan, c, re.search(r"<errorDescription>(.*?)<", r).group(1) if c != 200 and "errorDescription" in r else ""))
ok = c == 200
c, r = soap("GetSpecificPortMappingEntry", "<NewRemoteHost></NewRemoteHost><NewExternalPort>%d</NewExternalPort><NewProtocol>UDP</NewProtocol>" % PORT)
print("read back:", c, re.search(r"<NewInternalClient>(.*?)<", r).group(1) if c == 200 and "NewInternalClient" in r else r[:120])
c2, r2 = soap("DeletePortMapping", "<NewRemoteHost></NewRemoteHost><NewExternalPort>%d</NewExternalPort><NewProtocol>UDP</NewProtocol>" % PORT)
print("delete test mapping:", c2)
print("RESULT:", "UPnP works (router accepted and removed a port mapping)" if ok and c2 == 200 else "UPnP present but mapping failed")
