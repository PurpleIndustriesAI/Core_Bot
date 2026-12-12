"""Prepare a pinned, actual upstream OpenMausBot source checkout.
No dependency execution, remote write, existing workspace modification or credential copy.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
UPSTREAM='https://github.com/milind-soni/OpenMausBot.git'
REVISION='551b3a887f8fca2b2302af36e27132512177d92e'
# Blob ids were read from the pinned upstream GitHub source, not inferred.
FLEET='server/instance-fleets.ts'
BRAND='src/lib/brand.ts'
PAIR='src/pair/PairPage.tsx'
EXPECTED={FLEET:'c0fe1272a970716d4238cf75cfdc98266c0b603b',BRAND:'3e6560fec282dcdd7136ccde57a91a43378c3221',PAIR:'41afd97b232e2d3bc183261d927de71a4f6b6fcc'}
# Pinned hashes for visible application labels and the native command.
SERVER_BRAND='server/brand.ts'
CLI_INVOCATION='server/cli-invocation.ts'
CLI_USAGE='server/cli-usage.ts'
CLI_HEADLESS='server/headless/main.ts'
DEFAULT_BOT='packages/phone-protocol/src/default-bot.ts'
LEGACY_BOT='server/default-bot.ts'
ENGLISH='src/locales/en.json'
INDEX='index.html'
WEB_MANIFEST='public/manifest.webmanifest'
DESKTOP_MAIN='electron/main.mjs'
STARTUP_SCREEN='electron/startup-screen.mjs'
SYSTEM_TRAY='electron/system-tray.mjs'
WEB_BUILD='vite.config.ts'
LOGIN='server/headless/login.ts'
AVATAR='src/components/Avatar.tsx'
ABOUT='src/components/AboutDialog.tsx'
SETTINGS_NAV='src/components/settings/SettingsNav.tsx'
# Core Bot shows no paid MausBot Cloud offers unless the owner turns Promotional messages on.
FEATURE_FLAGS='src/lib/feature-flags.ts'
# The server reports that setting to the page, so it must say off when nothing was chosen.
SERVER_INDEX='server/index.ts'
# Desktop shell text a person reads: tray tooltip, window title and a screen lease message.
LENDING_TRAY='electron/lending-indicator.mjs'
WINDOW_TITLE='electron/environments.cjs'
SCREEN_LEASE='electron/host-screen-lease.mjs'
EXPECTED.update({
    SERVER_BRAND:'222d3741b6d5afee878d5acf23594488a610e93b',
    CLI_INVOCATION:'8aa11ad4f37d1bd24c339fa605a63f644bcce67c',
    CLI_USAGE:'dcfa4229a693c0babef6a153f0cc20ca44064bbe',
    CLI_HEADLESS:'6069002a02946910d1630690759605b2b23785d2',
    DEFAULT_BOT:'52bc8930a40cbfef2ad91743949669dc50245ca2',
    LEGACY_BOT:'7868d30f7bba71f873c89e0ce110c0a6c4773e77',
    ENGLISH:'3986962342e2feb4beed69abdb56df2732e29a6e',
    INDEX:'aac0df4145077f437b8e67a4be2a9bdacb8bb9f2',
    WEB_MANIFEST:'d658e97639f89479d657a7e56de3b2631141a92a',
    DESKTOP_MAIN:'2d533bb88744993010b41144614142368a306e79',
    STARTUP_SCREEN:'583209825f5a162b858b6f7a97e97d9d026f29ec',
    SYSTEM_TRAY:'cca6fac000d22717ea7ac0ecd28116bbdc9fd735',
    WEB_BUILD:'e20cf51f7c9afa10f4256b6f7684486d34c58adc',
    LOGIN:'fa6fe62db9469b85c026c78c9c75b334c9c8a030',
    AVATAR:'16ebc2ea9df16359e552785b419a358a83a421a4',
    ABOUT:'3a6c8cb6671d4de490002b5650ba68d883c7342c',
    SETTINGS_NAV:'1a2f23e0443ac271aa0f269a348bbbb909f02546',
    FEATURE_FLAGS:'d8858e7bf04c91e622e144ddecc4847ea532d6b9',
    SERVER_INDEX:'588c3f08a877b33e49725bbe8c359406cab8ed62',
    LENDING_TRAY:'a7db1ba4782fc24dfe7656ba7b6b580c751852ee',
    WINDOW_TITLE:'c75e3887717700d48676e77e5ddb59a2f6705e51',
    SCREEN_LEASE:'d766bb0b5203761611bf3495e8cc9bbde8d9b352',
})
# The basalt icon preset comes from Native/Engine_Listing.patch, which setup applies before the build.
ENTRY='  coreBotBasalt: { driver: "customAcp", displayName: "Basalt Qwen Local", icon: { kind: "preset", preset: "basalt" }, config: { cli: process.env.CORE_BOT_BASALT_ACP_COMMAND ?? "" } },\n'
PENTAGON_NAMES={
    'de':'Fünfeck', 'en':'Pentagon', 'es':'Pentágono', 'fa':'پنج‌ضلعی', 'fr':'Pentagone',
    'hi':'पंचभुज', 'id':'Segi lima', 'it':'Pentagono', 'ja':'五角形', 'ko':'오각형',
    'pl':'Pięciokąt', 'pt-br':'Pentágono', 'ru':'Пятиугольник', 'th':'ห้าเหลี่ยม',
    'tr':'Beşgen', 'uk':'Пʼятикутник', 'vi':'Ngũ giác', 'zh-tw':'五角形', 'zh':'五边形',
}

def blob_id(data):
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()

# Core Bot sells no MausBot Cloud. Upstream's one switch for every Cloud sale: the offer popup, What's new plan slides,
# Add a Cloud, the checkout and the product update emails sign up (updates-consent.mjs asks it before asking anyone).
CLOUD_OFFERS_OLD='function cloudOffersAllowed() {\n  return app.isPackaged && !desktopRemoteAccess && brandedBuild === false;\n}\n'
CLOUD_OFFERS_NEW=('function cloudOffersAllowed() {\n'
                  '  // Core Bot sells no MausBot Cloud: no Cloud offers, no Add a Cloud, no checkout and no update emails.\n'
                  '  return false;\n}\n')

# Upstream's company desktop flag hands every page the MausBot Cloud bridges (account, plan, Cloud backups,
# organization, send to Cloud, places together). Core Bot runs upstream's open source desktop instead.
COMPANY_DESKTOP_OLD='...(app.isPackaged && !desktopRemoteAccess ? ["--omb-company-desktop=1"] : [])'
COMPANY_DESKTOP_NEW='...([] /* Core Bot: open source desktop, no MausBot Cloud account, plan, backups or organization bridges */)'

def replace_count(src, old, new, count):
    if src.count(old)!=count: raise ValueError('Upstream patch anchor changed')
    return src.replace(old,new)

def replace_once(src, old, new):
    if src.count(old)!=1: raise ValueError('Upstream patch anchor changed')
    return src.replace(old,new,1)


def pentagon_locale(text, name):
    anchor=re.search(r'^  "mascot\.body\.hexagon": "[^"\n]+",\n',text,re.M)
    entry='  "mascot.body.pentagon": '+json.dumps(name,ensure_ascii=False)+',\n'
    if anchor:
        return text[:anchor.end()]+entry+text[anchor.end():]
    if text.startswith('{\n'):
        return text[:2]+entry+text[2:]
    raise ValueError('Upstream locale layout changed')

def transform(path, text):
    if path==LENDING_TRAY:
        return replace_once(text,'tray.setToolTip(`OpenMausBot: ${said}','tray.setToolTip(`Core Bot: ${said}')
    if path==WINDOW_TITLE:
        text=replace_count(text,'return `OpenMausBot — ${active.name}`;','return `Core Bot — ${active.name}`;',2)
        return replace_once(text,'  return "OpenMausBot";\n','  return "Core Bot";\n')
    if path==SCREEN_LEASE:
        text=replace_once(text,'return `OpenMausBot on this computer could not','return `Core Bot on this computer could not')
        return replace_once(text,'quit and reopen OpenMausBot on that computer.','quit and reopen Core Bot on that computer.')
    if path==SERVER_INDEX:
        return replace_once(text,'promotions: cfg.features?.promotions !== false,','promotions: cfg.features?.promotions === true,')
    if path==FEATURE_FLAGS:
        return replace_once(text,'  return config?.features?.promotions !== false;\n','  return config?.features?.promotions === true;\n')
    if path==FLEET:
        for anchor in ('export const DEFAULT_FLEET: InstanceConfigMap = {\n','export const PRODUCT_FLEET_ADDITIONS = {\n'):
            text=replace_once(text,anchor,anchor+ENTRY)
        return text
    if path in (BRAND,SERVER_BRAND):
        text=replace_once(text,'export const DEFAULT_BRAND: Brand = { name: "OpenMausBot" };','export const DEFAULT_BRAND: Brand = { name: "Core Bot" };')
        return replace_once(text,'export const PRODUCT_NAME = "MausBot";','export const PRODUCT_NAME = "Core Bot";')
    if path==PAIR:
        text=replace_once(
            text, '  const hint = noCodeHint(environment);\n',
            '  const hint = noCodeHint(environment);\n'
            '  const localWindowsCoreBot = productName() === "Core Bot" && environment?.platform === "win32"\n'
            '    && !environment.capabilities.cloudTeam && !environment.capabilities.cloudHome\n'
            '    && typeof location !== "undefined" && ["127.0.0.1", "localhost", "[::1]"].includes(location.hostname);\n',
        )
        text=replace_once(
            text, '{reasonWorthShowing(reason, reasonKey) && !connected ?',
            '{!localWindowsCoreBot && reasonWorthShowing(reason, reasonKey) && !connected ?',
        )
        text=replace_once(text,'>npx openmausbot pair</code>','>corebot pair</code>')
        return replace_once(text, '            {hint === "command" ? (', """            {localWindowsCoreBot ? (
              <section aria-labelledby="core-bot-pairing-help" className="mt-5 rounded-md border border-hairline/40 px-3 py-3 text-[13px] leading-relaxed text-ink-secondary">
                <h2 id="core-bot-pairing-help" className="font-medium text-ink">Get a Core Bot pairing code</h2>
                <ol className="mt-2 list-decimal space-y-1 pl-5">
                  <li>On this PC, open <strong>Start</strong> and search for <strong>Core Bot Sign In</strong>. If you only have <strong>Core Bot</strong>, open that shortcut for your first sign in.</li>
                  <li>Use the newest Brave tab. The code is filled in for you. Keep or edit the <strong>This device</strong> name and select <strong>Connect</strong>.</li>
                  <li>If the code has expired or has already been used, open <strong>Core Bot Sign In</strong> from Start again for a fresh code.</li>
                </ol>
                <p className="mt-2">From a terminal on this PC, run <code className="select-all rounded bg-inset px-1 text-ink">corebot pair --open</code>.</p>
                <p className="mt-2">To connect another device, get a code from <strong>Settings → Devices</strong> in an already connected Core Bot.</p>
              </section>
            ) : hint === "command" ? (""")

    if path==INDEX:
        text=replace_once(text,'content="OpenMausBot"','content="Core Bot"')
        text=replace_once(text,'type="image/svg+xml" href="/app-icon.svg"','type="image/png" href="/app-icon-192.png"')
        return replace_once(text,'<title>MausBot</title>','<title>Core Bot</title>')
    if path==WEB_MANIFEST:
        text=replace_once(text,'"name": "OpenMausBot"','"name": "Core Bot"')
        text=replace_once(text,'"short_name": "OpenMausBot"','"short_name": "Core Bot"')
        return replace_once(text, '"display": "standalone",',
                            '"display": "standalone",\n  "launch_handler": { "client_mode": "focus-existing" },')
    if path==DEFAULT_BOT:
        return replace_once(text,'export const DEFAULT_BOT_NAME = "MausBot";','export const DEFAULT_BOT_NAME = "Core Bot";')
    if path==LEGACY_BOT:
        return replace_once(text,'oldest.name === DEFAULT_BOT_NAME || oldest.color',
                            'oldest.name === DEFAULT_BOT_NAME || oldest.name === "MausBot" || oldest.color')
    if path==CLI_INVOCATION:
        return replace_once(text,'  return "openmausbot";','  return "corebot";')
    if path==CLI_USAGE:
        text=re.sub(r'^Install once with .*?\nOr run without a global install: .*?required\.$',
                    'Use the Core Bot command for the installed app. Node 24 or newer is required.',text,flags=re.M)
        text=text.replace('openmausbot','corebot').replace('or OPENMAUSBOT_URL','or COREBOT_URL').replace('or OPENMAUSBOT_TOKEN','or COREBOT_TOKEN')
        return text
    if path==CLI_HEADLESS:
        return replace_once(text,'const text = VERB_HELP[parsed.verb] ?? HEADLESS_USAGE;',
                            'const text = (VERB_HELP[parsed.verb] ?? HEADLESS_USAGE).replace(/\\bopenmausbot\\b/g, "corebot");')
    if path==LOGIN:
        text=replace_once(text,'const label = `openmausbot CLI on ${hostname().slice(0, 50)}`;','const label = `Core Bot CLI on ${hostname().slice(0, 50)}`;')
        return re.sub(r'(?<![\w./:-])openmausbot (?=(?:login|connect|account)\b)', 'corebot ', text)
    if path in (ABOUT, SETTINGS_NAV):
        return replace_once(text,'src="/app-icon.svg"','src="/app-icon-192.png"')
    if path==AVATAR:
        text=replace_once(text, '    name?: string;\n    color: MausColor;', '    name?: string;\n    defaultBot?: object;\n    color: MausColor;')
        return replace_once(text, '  if (outcome !== "flatImage") {', """  if (bot.defaultBot && !profile.avatarUrl && !bot.mascotBody) {
    return <img
      {...avatarMarks("bot", "picture")}
      data-bot-state={mascotProps.state ?? "idle"}
      className="shrink-0 object-contain"
      src="/app-icon-192.png"
      alt={label ?? bot.name ?? "Core Bot"}
      width={size}
      height={size}
    />;
  }
  if (outcome !== "flatImage") {""")
    if path==ENGLISH:
        usage_line='  "limits.unavailable": "quota unavailable",\n'
        text=replace_once(text,usage_line,usage_line+"""  "limits.notReported": "usage not reported",
  "limits.noUsageReported": "{engine} doesn't report remaining usage, so there is no limit to show here.",
  "coreBot.basaltVision.title": "Basalt Vision",
  "coreBot.basaltVision.native": "Model vision",
  "coreBot.basaltVision.nativeDescription": "Sends images to the paired Basalt model. Requires image support on that computer.",
  "coreBot.basaltVision.ocr": "Windows OCR",
  "coreBot.basaltVision.ocrDescription": "Extracts readable text from images before sending the request to Basalt.",
  "coreBot.basaltVision.opencv": "OpenCV",
  "coreBot.basaltVision.opencvDescription": "Describes image layout and structure before sending the request to Basalt.",
""")
        text=replace_once(text,'Someone ran openmausbot login in a terminal on this computer.',
                          'Someone started a Core Bot terminal session on this computer.')
        text=replace_once(text,'Someone ran openmausbot login on another computer ({source}).',
                          'Someone started a Core Bot terminal session on another computer ({source}).')
        text=re.sub(r'(?<![\w./:-])openmausbot (?=(?:login|connect|pair|serve)\b)', 'corebot ', text)
        text=replace_once(
            text, 'Only the {app} app on this computer can let a bot use it. Open the app here to use it.',
            'This window is a browser client. Use the native {app} Windows application for access to this computer. Approved integrations work through their own permissions.',
        )
        return ''.join(
            re.sub(r'\b(?:OpenMausBot|MausBot)\b(?! (?:Cloud|Relay|team)\b)', 'Core Bot', line)
            if not re.search(r'https?://|open.source (?:project|repository)',line,re.I) else line
            for line in text.splitlines(keepends=True)
        )
    if path==DESKTOP_MAIN:
        # Core Bot sells no MausBot Cloud: this one switch gates the Cloud offer popup, What's new plan slides,
        # Add a Cloud, the checkout and the update emails sign up.
        text=replace_once(text,CLOUD_OFFERS_OLD,CLOUD_OFFERS_NEW)
        text=replace_count(text,COMPANY_DESKTOP_OLD,COMPANY_DESKTOP_NEW,3)
        text=replace_once(text, 'if (!app.requestSingleInstanceLock()) {',
                            'if (process.platform === "win32") app.setAppUserModelId("PurpleIndustriesAI.CoreBot");\n\nif (!app.requestSingleInstanceLock()) {')
        text=replace_once(text, 'OpenMausBot is already running — focusing that window',
                            'Core Bot is already running. Focusing that window.')
        text=replace_once(
            text, '  for (let attempt = 0; attempt < 2; attempt++) {\n    for (const port of DESKTOP_PORTS) {',
            """  const requestedPort = Number(process.env.CORE_BOT_DESKTOP_PORT);
  const ports = Number.isInteger(requestedPort) && requestedPort >= 1024 && requestedPort <= 65534
    ? [requestedPort] : DESKTOP_PORTS;
  for (let attempt = 0; attempt < 2; attempt++) {
    for (const port of ports) {""",
        )
        text=replace_once(text, 'function createWindow({ deferNavigation = false } = {}) {', """function preferredWindowsWorkArea() {
  if (process.platform !== "win32") return null;
  const primary = screen.getPrimaryDisplay();
  return screen.getAllDisplays().find(display => display.id !== primary.id && display.workArea.width > display.workArea.height)?.workArea
    ?? screen.getAllDisplays().find(display => display.id !== primary.id)?.workArea
    ?? null;
}

function createWindow({ deferNavigation = false } = {}) {""")
        text=replace_once(
            text, '  const restored = resolveWindowState(windowStateFile.read(), displays.map((display) => display.workArea));',
            """  const saved = windowStateFile.read();
  const area = saved ? null : preferredWindowsWorkArea();
  const initial = area ? { bounds: { x: area.x + 24, y: area.y + 24, width: 1040, height: 760 } } : null;
  const restored = resolveWindowState(saved ?? initial, displays.map((display) => display.workArea));""",
        )
        return replace_once(
            text, '    BrowserWindow, iconPath: APP_ICON, isQuitting:',
            '    BrowserWindow, iconPath: APP_ICON, workArea: preferredWindowsWorkArea(), isQuitting:',
        )
    if path==STARTUP_SCREEN:
        text=replace_once(text, 'title: "OpenMausBot", autoHideMenuBar:', 'title: "Core Bot", autoHideMenuBar:')
        text=replace_once(text, '<title>OpenMausBot</title>', '<title>Core Bot</title>')
        text=replace_once(text, '<h1>OpenMausBot</h1>', '<h1>Core Bot</h1>')
        text=replace_once(text, '  onHide, isHidden = () => false, onShow, onFinished, onReveal, t, lang,',
                            '  onHide, isHidden = () => false, onShow, onFinished, onReveal, t, lang, workArea,')
        return replace_once(text, '    width: 440, height: 300, resizable: false, maximizable: false,',
                            """    width: 440, height: 300, resizable: false, maximizable: false,
    ...(workArea ? { x: workArea.x + Math.max(0, Math.round((workArea.width - 440) / 2)),
      y: workArea.y + Math.max(0, Math.round((workArea.height - 300) / 2)) } : {}),""")
    if path==SYSTEM_TRAY:
        anchor='tray.setToolTip("OpenMausBot");'
        if text.count(anchor)!=2: raise ValueError('Upstream tray tooltip anchors changed')
        return text.replace(anchor,'tray.setToolTip("Core Bot");')
    if path==WEB_BUILD:
        return replace_once(text, '      output: {\n        manualChunks(id) {',
                            '      output: {\n        assetFileNames: "assets/[name]-[hash][extname]",\n        manualChunks(id) {')
    raise ValueError('Unexpected patch path')

def checked_source_files(dest):
    staged={}
    for rel, expected in EXPECTED.items():
        p=dest/rel
        raw=p.read_bytes()
        if blob_id(raw)!=expected: raise ValueError('Pinned upstream blob mismatch: '+rel)
        staged[p]=transform(rel,raw.decode('utf-8')).encode('utf-8')
    return staged

def clean_env():
    env={k:v for k,v in os.environ.items() if not re.search(r'TOKEN|SECRET|PASSWORD|API_KEY|ACCESS_KEY|PRIVATE_KEY|^AWS_|^AZURE_|^GH_|^GITHUB_|^GIT_CONFIG|^GIT_DIR$|^GIT_WORK_TREE$|^GIT_SSH',k,re.I)}
    env.update(GIT_TERMINAL_PROMPT='0',GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL=os.devnull,GIT_LFS_SKIP_SMUDGE='1')
    return env

def run_git(cwd, *args, capture=False):
    git=shutil.which('git')
    if not git: raise RuntimeError('Install Git from its official source first')
    return subprocess.run([git,'-c','core.hooksPath='+os.devnull,'-c','core.autocrlf=false','-c','credential.helper=','-c','safe.directory=*',*args],cwd=cwd,env=clean_env(),check=True,timeout=900,stdout=subprocess.PIPE if capture else None,text=True).stdout

def prepare(dest):
    dest=dest.absolute()
    if dest.exists() or dest.is_symlink(): raise ValueError('Choose a new directory; existing workspaces are never overwritten')
    if dest.parent.resolve()!=dest.parent or not dest.parent.is_dir(): raise ValueError('Use a canonical existing local parent directory')
    dest.mkdir()
    run_git(dest,'init','--quiet')
    run_git(dest,'fetch','--depth=1','--no-tags',UPSTREAM,REVISION)
    run_git(dest,'checkout','--detach','FETCH_HEAD')
    if run_git(dest,'rev-parse','HEAD',capture=True).strip()!=REVISION: raise RuntimeError('Upstream revision mismatch')
    if not all((dest/p).is_file() for p in ('LICENSE','NOTICE','LICENSING.md','package.json','pnpm-lock.yaml')): raise RuntimeError('Incomplete upstream source or license files')
    staged=checked_source_files(dest)
    for language, name in PENTAGON_NAMES.items():
        locale=dest/'src'/'locales'/(language+'.json')
        body=staged.get(locale,locale.read_bytes()).decode('utf-8')
        if language=='en':
            for shape, label in (('house','House'),('wedge','Wedge'),('tablet','Tablet'),
                                 ('square','Square'),('flower','Flower'),('heart','Heart')):
                if f'"mascot.body.{shape}"' not in body:
                    body=body[:2]+f'  "mascot.body.{shape}": "{label}",\n'+body[2:]
        staged[locale]=pentagon_locale(body,name).encode('utf-8')
    # OSS edition only, in the newly created checkout. Preserve original commit for provenance.
    for rel in ('enterprise','.github/workflows'):
        if (dest/rel).exists(): run_git(dest,'rm','-r','--',rel)
    for path, content in staged.items(): path.write_bytes(content)
    body_patch=ROOT/'Native'/'Pentagon_Body.patch'
    run_git(dest,'apply','--check',str(body_patch))
    run_git(dest,'apply',str(body_patch))
    addon=dest/'Core_Bot_Addon'
    (addon/'Native').mkdir(parents=True)
    (addon/'Native'/'Branding').mkdir()
    (addon/'Runtime').mkdir()
    for name in ('Basalt_ACP.py','CoreBot_CLI.py','Launch.py','Stage_Windows_Host.py','Task_Handoff.py','Windows_App_Window.py','Windows_Icon.py','README.md'):
        shutil.copyfile(ROOT/'Native'/name,addon/'Native'/name)
    for source_name, output in (
        ('Core_Bot.ico','Core_Bot_Addon/Native/Branding/Core_Bot.ico'),
        ('Core_Bot.ico','build/icon.ico'),
        ('Core_Bot.png','electron/resources/app-icon.png'),
        ('Core_Bot.png','public/app-icon-512.png'),
        ('Core_Bot_192.png','public/app-icon-192.png'),
        ('Core_Bot_180.png','public/apple-touch-icon.png'),
        ('FreeChain.png','public/freechain-mark.png'),
    ):
        shutil.copyfile(ROOT/'Native'/'Branding'/source_name,dest/output)
    shutil.copyfile(ROOT/'corebot.cmd', addon/'corebot.cmd')
    for name in ('basalt_connection.py','basalt_remote.py','local_trial.py','transports.py','core_bot.py','github_cli_mcp.py'):
        shutil.copyfile(ROOT/'Runtime'/name,addon/'Runtime'/name)
    shutil.copyfile(ROOT/'Config'/'Task_Handoff_Example.json',addon/'Task_Handoff_Example.json')
    (addon/'UPSTREAM.json').write_text(json.dumps({'revision':REVISION,'source':UPSTREAM,'patches':EXPECTED,'edition':'oss','native_build_verified':False},indent=2)+'\n',encoding='utf-8')
    # Patch reported advisories and the tar 8 API change before any dependency install.
    sys.path.insert(0,str(ROOT/'Native'))
    from Apply_Security_Overrides import apply as apply_security
    apply_security(dest)
    print('Actual upstream source staged with native Core Bot modifications.')
    print('Review git diff HEAD and license notices before installing dependencies or launching.')
    print('This is an OSS source trial, not a signed desktop release. No remote writes.')
    return dest

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('destination',nargs='?',type=Path,default=ROOT.parent/'OpenMausBot_Source')
    a=p.parse_args()
    try: prepare(a.destination)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e:
        print('Preparation stopped:',str(e),file=sys.stderr);sys.exit(1)
