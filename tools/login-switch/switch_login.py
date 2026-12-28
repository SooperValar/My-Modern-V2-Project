#!/usr/bin/env python3
"""The one-time switch to encrypted, hashed logins, run in Ubuntu:
    switch_login.py check   look only: is everything ready?
    switch_login.py go      switch over (nobody online; asks for the private backup key to test the backup first)
    switch_login.py undo    back to exactly how it was before "go" (asks for the private backup key)
Everything it needs to go back is in one encrypted file, ~/myv2-switch/before.tar.gz.age."""
import getpass, glob, hashlib, io, json, os, re, shutil, socket, ssl, subprocess, sys, tarfile, tempfile, time

HOME = os.environ.get('MYV2_HOME') or os.path.expanduser('~')
WIN = os.environ.get('MYV2_WIN') or '/mnt/c/Users/Cody/Desktop/MyV2/Server'
NAME = os.environ.get('MYV2_NAME') or 'myv2astonia.duckdns.org'
HERE = os.path.dirname(os.path.abspath(__file__))
SW, TLS = os.path.join(HOME, 'myv2-switch'), os.path.join(HOME, 'myv2-tls')
BACKUP = os.path.join(SW, 'before.tar.gz.age')
BUILD = os.path.join(SW, 'build')


def die(msg):
    sys.exit('\nSTOPPED: ' + msg)


def console(cmd):
    try:
        with socket.create_connection(('127.0.0.1', 5556), timeout=3) as s:
            s.sendall(cmd.encode() + b'\n')
            buf = b''
            while not buf.endswith(b'.\n'):
                d = s.recv(65536)
                if not d:
                    break
                buf += d
            return buf.decode('latin-1')
    except OSError:
        return None


def running():
    out = subprocess.run(['pgrep', '-x', 'server'], capture_output=True, text=True).stdout.split()
    return any(open('/proc/%s/stat' % p).read().rsplit(')', 1)[1].split()[0] != 'Z' for p in out if os.path.exists('/proc/%s/stat' % p))


def nobody_online():
    m = re.search(r'online=(\d+)', console('status') or '')
    return bool(m) and m.group(1) == '0'


def live_files():
    """everything that changes: the world, the backups of deleted characters, the program and its source"""
    pats = ['.dat/*.dat', '.dat/mapedit-backups/deleted/*.chr', '*.c', '*.h', '*.S', 'Makefile', 'server']
    return sorted(os.path.relpath(f, HOME) for p in pats for f in glob.glob(os.path.join(HOME, p)) if os.path.isfile(f))


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def ask_key():
    return getpass.getpass('Private backup key (nothing shows while you type or paste): ').strip().upper()


def unpack(key, folder):
    """the encrypted backup into a folder; every file is checked against the list inside it"""
    r, w = os.pipe()
    os.write(w, key.encode() + b'\n')
    os.close(w)
    with tempfile.TemporaryFile(dir=SW) as plain:
        res = subprocess.run(['age', '-d', '-i', '/dev/fd/%d' % r, BACKUP], stdout=plain, stderr=subprocess.DEVNULL, pass_fds=(r,))
        os.close(r)
        if res.returncode:
            return None
        plain.seek(0)
        with tarfile.open(fileobj=plain, mode='r:gz') as tf:
            for m in tf:
                if not m.isfile() or m.name.startswith('/') or '..' in m.name:
                    die('the backup holds something unexpected')
                dst = os.path.join(folder, m.name)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with tf.extractfile(m) as a, open(dst, 'wb') as b:
                    shutil.copyfileobj(a, b)
                os.chmod(dst, m.mode & 0o777)
    names = json.load(open(os.path.join(folder, 'MANIFEST')))
    if any(sha(os.path.join(folder, n)) != h for n, h in names.items()):
        die('the backup is damaged')
    return names


def editor(action):
    """the running editor starts the game, like the button on its Server page"""
    rid = '%s-%d' % (action, time.time())
    p = os.path.join(WIN, 'control', 'requests', rid)
    with open(p + '.tmp', 'w') as f:
        json.dump({'id': rid, 'action': action}, f)
    os.rename(p + '.tmp', p + '.json')
    ans = os.path.join(WIN, 'control', 'responses', rid + '.json')
    for _ in range(120):
        if os.path.exists(ans):
            time.sleep(.5)
            return json.load(open(ans)).get('ok')
        time.sleep(1)
    return False


def stop_game():
    if running():
        if not nobody_online():
            die('somebody is online (or the game does not answer).')
        console('shutdown')
        for _ in range(90):
            if not running():
                break
            time.sleep(1)
        else:
            die('the game did not stop.')
    time.sleep(1)
    print('  the game is stopped')


def tls_ok():
    try:
        with socket.create_connection(('127.0.0.1', 5555), timeout=5) as s, ssl.create_default_context().wrap_socket(s, server_hostname=NAME):
            return ''
    except (OSError, ssl.SSLError) as e:
        return str(e)


def check(quiet=False):
    bad = []

    def ck(ok, good, wrong):
        if not quiet or not ok:
            print('  %s  %s' % ('ok ' if ok else 'NO ', good if ok else wrong))
        if not ok:
            bad.append(wrong)
    ck(not os.path.exists(os.path.join(TLS, 'stunnel.conf')), 'not switched over yet', 'this PC is already switched over')
    ck(os.path.exists(os.path.join(TLS, 'stunnel.conf.ready')), 'the stunnel settings are waiting', 'run setup.sh first')
    cert = os.path.join(TLS, 'cert.pem')
    r = subprocess.run(['openssl', 'verify', '-verify_hostname', NAME, '-untrusted', cert, cert], capture_output=True, text=True)
    ck(r.returncode == 0, 'the certificate is real and for ' + NAME, 'the certificate is missing, a practice one or for another name')
    ck(subprocess.run(['openssl', 'x509', '-checkend', str(21 * 86400), '-noout', '-in', cert], capture_output=True).returncode == 0,
       'it is good for more than three weeks', 'the certificate runs out soon')
    ck(bool(shutil.which('stunnel4') and shutil.which('age')), 'stunnel and age are installed', 'stunnel or age is missing')
    ck(os.path.exists('/usr/include/sodium.h'), 'libsodium is installed', 'libsodium-dev is missing')
    key = os.path.join(HOME, 'backup-public-key.txt')
    ck(os.path.exists(key) and re.search(r'^age1[0-9a-z]{58}$', open(key).read(), re.M) is not None, 'the public backup key is there', 'no backup key')
    ck(os.path.exists(os.path.join(WIN, 'auth.c')), 'the new server source is in the Windows folder', 'the new server source is not in the Windows folder')
    try:
        st = os.path.join(WIN, 'control', 'status.json')
        new = 'tls' in json.load(open(st)) and time.time() - os.path.getmtime(st) < 60
    except (OSError, ValueError):
        new = False
    ck(new, 'the new editor is running', 'the editor is not running, or it is the old one')
    ck(running() and nobody_online(), 'the game runs and nobody is online', 'somebody is online, or the game is not running')
    free = shutil.disk_usage(HOME).free
    ck(free > 2 << 30, 'enough free space', 'less than 2 GB free')
    return bad


def build():
    shutil.rmtree(BUILD, ignore_errors=True)
    os.makedirs(os.path.join(BUILD, '.obj'))
    for f in glob.glob(os.path.join(WIN, '*.[chS]')) + [os.path.join(WIN, 'Makefile')]:
        shutil.copy2(f, BUILD)
    if os.path.exists(os.path.join(BUILD, 'password.c')):
        os.remove(os.path.join(BUILD, 'password.c'))        # the old key changer: gone
    for _ in range(2):
        r = subprocess.run(['make', 'server'], cwd=BUILD, capture_output=True, text=True)
    if r.returncode or not os.path.exists(os.path.join(BUILD, 'server')):
        print(r.stderr[-1500:])
        die('the new server does not build. Nothing was changed.')


def go():
    os.makedirs(SW, 0o700, exist_ok=True)
    if check(quiet=True):
        die('not everything is ready. Nothing was changed.')
    if os.path.exists(BACKUP):
        die('there is already a %s from an earlier switch. Move it away first.' % BACKUP)
    print('1. Building the new server (the game still runs) ...')
    build()
    print('2. Stopping the game ...')
    stop_game()
    try:
        print('3. Encrypted backup of the world and the old server ...')
        rcp = re.search(r'^age1[0-9a-z]{58}$', open(os.path.join(HOME, 'backup-public-key.txt')).read(), re.M).group()
        names = {f: sha(os.path.join(HOME, f)) for f in live_files()}
        p = subprocess.Popen(['age', '-r', rcp, '-o', BACKUP + '.part'], stdin=subprocess.PIPE)
        with tarfile.open(fileobj=p.stdin, mode='w|gz') as tf:
            m = json.dumps(names).encode()
            ti = tarfile.TarInfo('MANIFEST'); ti.size = len(m); ti.mode = 0o600
            tf.addfile(ti, io.BytesIO(m))
            for f in names:
                tf.add(os.path.join(HOME, f), arcname=f)
        p.stdin.close()
        if p.wait():
            die('the backup failed. Nothing was changed; start the game again in the editor.')
        os.rename(BACKUP + '.part', BACKUP)
        print('   Now a test: can your key open it?')
        for _ in range(3):
            with tempfile.TemporaryDirectory(dir=SW) as t:
                got = unpack(ask_key(), t)
            if got:
                break
            print('   That key does not open it.')
        else:
            got = None
        if not got or set(got) != set(names):
            os.remove(BACKUP)
            die('the backup could not be opened. Nothing was changed; start the game again in the editor.')
        print('   Yes: %d files, all identical.' % len(got))
    except (KeyboardInterrupt, EOFError):
        for f in (BACKUP, BACKUP + '.part'):
            if os.path.exists(f):
                os.remove(f)
        die('Nothing was changed; start the game again in the editor.')
    try:
        print('4. Installing the new server ...')
        for f in glob.glob(os.path.join(BUILD, '*.[chS]')) + [os.path.join(BUILD, 'Makefile'), os.path.join(BUILD, 'server')]:
            shutil.copy2(f, HOME)
        for f in glob.glob(os.path.join(BUILD, '.obj', '*.o')):
            os.makedirs(os.path.join(HOME, '.obj'), exist_ok=True)
            shutil.copy2(f, os.path.join(HOME, '.obj'))
        for f in ('password.c', 'password'):
            if os.path.exists(os.path.join(HOME, f)):
                os.remove(os.path.join(HOME, f))
        print('5. Removing the old keys and plain-text passwords ...')
        r = subprocess.run(['./server', 'authswitch'], cwd=HOME, capture_output=True, text=True)
        line = next((x for x in r.stdout.splitlines() if x.startswith('authswitch:')), '')
        print('   ' + (line or 'no answer'))
        if r.returncode or not line:
            raise RuntimeError('the old logins could not be removed')
        subprocess.run([sys.executable, os.path.join(HERE, 'clean_logs.py')] + [os.path.join(HOME, f) for f in ('server.log', 'server.log.1', 'editor.log')], check=True)
        print('6. Turning on the encrypted connection and starting the game ...')
        os.rename(os.path.join(TLS, 'stunnel.conf.ready'), os.path.join(TLS, 'stunnel.conf'))
        if not editor('start'):
            raise RuntimeError('the game did not start')
        for _ in range(60):
            why = tls_ok()
            if not why:
                break
            time.sleep(1)
        if why:
            raise RuntimeError('the encrypted connection does not work: ' + why)
    except Exception as e:
        die('%s\nGo back to how it was with:  python3 %s undo' % (e, os.path.abspath(__file__)))
    shutil.rmtree(BUILD, ignore_errors=True)
    print('\nDONE. Every old .moa file has stopped working.\nNow: editor, Players page, your character, Account, "Reset login" for a new .moa.')


def undo():
    if not os.path.exists(BACKUP):
        die('there is no backup from a switch (%s).' % BACKUP)
    print('This puts the world, the logins and the old server back to %s.\nEverything played since then is lost.' %
          time.strftime('%b %d, %H:%M', time.localtime(os.path.getmtime(BACKUP))))
    if input('Type UNDO to go on: ').strip() != 'UNDO':
        die('nothing was changed.')
    with tempfile.TemporaryDirectory(dir=SW) as t:
        names = unpack(ask_key(), t)
        if not names:
            die('that key does not open the backup. Nothing was changed.')
        stop_game()
        conf = os.path.join(TLS, 'stunnel.conf')
        if os.path.exists(conf):
            os.rename(conf, conf + '.ready')                # first: or the editor starts it again
        time.sleep(3)
        try:
            pid = int(open(os.path.join(TLS, 'stunnel.pid')).read())
            if 'stunnel' in open('/proc/%d/comm' % pid).read():
                os.kill(pid, 15)
        except (OSError, ValueError):
            pass
        for f in live_files():
            if f not in names:
                os.remove(os.path.join(HOME, f))            # new since the switch: auth.dat, auth.c ...
        for n in names:
            os.makedirs(os.path.dirname(os.path.join(HOME, n)), exist_ok=True)
            shutil.copy2(os.path.join(t, n), os.path.join(HOME, n))
        if any(sha(os.path.join(HOME, n)) != h for n, h in names.items()):
            die('not every file could be put back. The backup is still there: run undo again.')
    shutil.rmtree(os.path.join(HOME, '.obj'), ignore_errors=True)
    os.makedirs(os.path.join(HOME, '.obj'))
    print('  %d files are back, all identical' % len(names))
    if not editor('start'):
        die('the files are back, but the game did not start: start it in the editor.')
    os.rename(BACKUP, BACKUP.replace('.tar', time.strftime('-undone-%Y%m%d-%H%M%S.tar')))
    print('\nDONE. The old server runs again; the old .moa files and the older client work.')


if __name__ == '__main__':
    what = sys.argv[1] if len(sys.argv) == 2 else ''
    if what == 'check':
        print('\nReady.' if not check() else '\nNot ready yet.')
    elif what == 'go':
        go()
    elif what == 'undo':
        undo()
    else:
        sys.exit(__doc__)
