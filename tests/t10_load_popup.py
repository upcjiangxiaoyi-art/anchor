"""
t10_load_popup.py — 跟上酒馆 1.20 的改动：读取失败时屏幕上只有一个弹窗（1.2.15），认得出保存的是哪个聊天（1.2.16）。

酒馆 1.20 起读取失败会自己弹窗、点了确定就刷新页面，刷新前读取和保存都锁着。小锚要让位，只挂一条中文提示。
弹窗部分按跑着的酒馆版本选一半跑，认聊天的部分两种都跑：
  ≥ 1.20：角色聊天和群聊的五条失败路径，都只有酒馆那一个弹窗；刷新得慢也不冒出第二个；刷新后聊天完整、保存正常。
  < 1.20：群聊断网时屏幕上正好开着别的弹窗 → 等它关了再弹小锚自己的；等的时候已经读回来了就不弹。
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import stlib as L  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(__file__).parent / 'out'
NAME, GROUP = 'popup-40', 'popup-group-40'
N = 40
DIALOGS = '() => [...document.querySelectorAll("dialog[open]")].map(d => ({ ours: !!d.querySelector(".ca-dialog"), text: d.innerText }))'
HINT = '服务器上的存档没有被动'


def toasts(pg):
    return pg.evaluate('() => [...document.querySelectorAll("#toast-container .toast")].map(t => t.innerText)')


def open_current(pg, kind, gid):
    if kind == 'c':
        L.select_char(pg)
        L.open_chat(pg, NAME)
    else:
        L.open_group(pg, gid)
    L.wait_js(pg, f'ctx.chat.length >= {N}')


def new_st(pg, C, gid):
    reload_js = 'ctx.reloadCurrentChat().catch(() => {});'
    cut = json.dumps([{'chat_metadata': {}}, {'name': 'x', 'mes': '下到一半'}])[:-6]
    paths = [
        ('角色聊天重新读取时断网', 'c', 'abort', None, reload_js),
        ('角色聊天打开时 502', 'c', 502, None, f'ctx.openCharacterChat({json.dumps(NAME)}).catch(() => {{}});'),
        ('角色聊天内容下到一半断了', 'c', 200, cut, reload_js),
        ('群聊重新读取时断网', 'g', 'abort', None, reload_js),
        ('群聊重新读取时 502', 'g', 502, None, reload_js),
    ]
    for i, (name, kind, mode, body, js) in enumerate(paths):
        C.section(name)
        floors = (lambda: L.floors(NAME)) if kind == 'c' else (lambda: L.group_floors(GROUP))
        open_current(pg, kind, gid)
        before = floors()
        f = L.Fault(pg, '**/api/chats/get' if kind == 'c' else '**/api/chats/group/get', mode=mode, body=body)
        L.ev(pg, js)
        pg.wait_for_selector('dialog[open]', timeout=20000)
        pg.wait_for_timeout(3000)
        ds, ts = pg.evaluate(DIALOGS), toasts(pg)
        C.ok(f.hits >= 1 and len(ds) == 1 and not ds[0]['ours'], '屏幕上只有酒馆那一个弹窗，小锚没有叠上去', str(ds))
        C.ok(sum(HINT in t for t in ts) == 1, '小锚用一条中文提示说明：存档没事、点掉弹窗、刷新后再打开', str(ts))
        C.ok(floors() == before, f'服务器上的存档还是 {before} 楼')
        if i == 0:
            pg.screenshot(path=str(OUT / 't10_popup.png'))
        f.remove()
        # 点确定后酒馆要刷新页面。第一轮把刷新按住几秒（手机网慢时就这样）：这期间小锚的弹窗也不能冒出来。
        # 刷新被按住时 Playwright 的点击和 evaluate 都会一直等，所以让页面自己点、自己采样，记进 sessionStorage 等刷新后再看
        pg.evaluate('''() => { window.__old = true; sessionStorage.setItem('t10', '[0,0]'); let n = 0, ours = 0;
            setInterval(() => { n++; ours += document.querySelectorAll('dialog[open] .ca-dialog').length; sessionStorage.setItem('t10', JSON.stringify([n, ours])); }, 100);
            setTimeout(() => document.querySelector('dialog[open] .popup-button-ok').click(), 50); }''')
        if i == 0:
            hold = L.Hold(pg, L.BASE + '/')
            pg.wait_for_timeout(6000)
            held = len(hold.held)
            hold.remove()
        pg.wait_for_function('() => !window.__old', timeout=30000)
        n, ours = pg.evaluate('() => JSON.parse(sessionStorage.getItem("t10"))')
        C.ok(ours == 0 and (i > 0 or (held and n >= 40)), '点了确定到页面刷新之间，小锚的弹窗也没有冒出来' + ('（刷新故意拖了几秒）' if i == 0 else ''), str((n, ours)))
        L.goto_app(pg, ext=True)
        open_current(pg, kind, gid)
        L.ev(pg, 'await ctx.executeSlashCommandsWithOptions(arg);', f'/send 刷新后发的 {i}')
        pg.wait_for_timeout(1000)
        C.ok(not pg.evaluate(DIALOGS) and L.chat_len(pg) == before + 1 and floors() == before + 1, '刷新后重新打开：聊天完整，发消息能存上，没有多余的弹窗', f'len={L.chat_len(pg)} disk={floors()} {pg.evaluate(DIALOGS)}')


def old_st(pg, C, gid):
    def fail_behind_popup():
        L.ev(pg, 'ctx.callGenericPopup("别的弹窗", ctx.POPUP_TYPE.TEXT);')
        pg.wait_for_selector('dialog[open]')
        f = L.Fault(pg, '**/api/chats/group/get', mode='abort')
        L.ev(pg, 'ctx.reloadCurrentChat().catch(() => {});')
        pg.wait_for_timeout(3000)
        f.remove()
        return pg.evaluate(DIALOGS), toasts(pg)

    C.section('群聊断网时正好开着别的弹窗')
    open_current(pg, 'g', gid)
    ds, ts = fail_behind_popup()
    C.ok(len(ds) == 1 and not ds[0]['ours'] and sum(HINT in t for t in ts) == 1, '不叠在别的弹窗上，先挂一条提示', str((ds, ts)))
    pz = L.poison(pg, f'g|{GROUP}')
    spy = L.Spy(pg, '**/api/chats/group/save')
    L.ev(pg, 'await ctx.saveChat();')
    pg.wait_for_timeout(500)
    C.ok(pz and pz['confirmed'] and not spy.calls and L.group_floors(GROUP) == N, '等的时候守门照常：空聊天的保存被拦下，存档没动', str((pz, len(spy.calls))))
    spy.remove()
    pg.click('dialog[open] .popup-button-ok')
    pg.wait_for_selector('dialog[open] .ca-dialog', timeout=8000)
    ds = pg.evaluate(DIALOGS)
    C.ok(len(ds) == 1 and '没有读取成功' in ds[0]['text'] and not any('先点掉屏幕上的弹窗' in t for t in toasts(pg)), '那个弹窗关了、页面也没刷新：这才弹小锚自己的，提示收起来', str(ds))
    L.click_dialog_button(pg, '重新读取')
    L.wait_js(pg, f'ctx.chat.length === {N}')
    C.ok(True, '点「重新读取」读回来了')

    C.section('等的时候聊天已经读回来了')
    pg.wait_for_timeout(1000)
    ds, _ = fail_behind_popup()
    L.ev(pg, 'await ctx.reloadCurrentChat();')
    L.wait_js(pg, f'ctx.chat.length === {N}')
    pg.click('dialog[open] .popup-button-ok')
    pg.wait_for_timeout(4000)
    C.ok(len(ds) == 1 and not pg.evaluate(DIALOGS) and not any('先点掉屏幕上的弹窗' in t for t in toasts(pg)), '不再弹窗，提示也收起来', str(pg.evaluate(DIALOGS)))


def save_owner(pg, C):
    """1.20 的保存请求体结尾多了 new_chat，1.2.15 及以前认不出文件名，别的文件的保存全算到当前聊天头上"""
    C.section('保存算在哪个聊天头上')
    L.write_chat(NAME, N)
    open_current(pg, 'c', None)
    key = f'c|{L.CHAR_AVATAR}|{NAME}'
    n0 = L.floors(NAME)
    pg.evaluate('() => { ChatAnchor.state.lastSave.clear(); ChatAnchor.state.retryQuick = [6000]; }')
    names = []

    def only_current_fails(route, request):  # 当前聊天一直存不上，别的文件能存上
        name = json.loads(request.post_data_buffer.decode('utf-8'))['file_name']
        names.append(name)
        route.fulfill(status=500, body='x') if name == NAME else route.continue_()
    pg.route('**/api/chats/save', only_current_fails)
    t0 = pg.evaluate('() => Date.now()')
    L.ev(pg, "await ctx.executeSlashCommandsWithOptions('/send 这条先存不上');")
    pg.wait_for_timeout(800)
    L.ev(pg, "await ctx.executeSlashCommandsWithOptions('/checkpoint-create mesId=5 存档点甲');")
    pg.wait_for_timeout(800)
    st = pg.evaluate('() => Object.fromEntries([...ChatAnchor.state.lastSave].map(([k, v]) => [k, v.ok]))')
    lg = [r['msg'] for r in L.ca_log(pg) if r['ts'] >= t0]
    C.ok('存档点甲' in names and st == {key: False, f'c|{L.CHAR_AVATAR}|存档点甲': True}, '存档点存上了、当前聊天没存上，各记各的', str((names, st)))
    C.ok(not any('补存成功' in m for m in lg), '没有把存档点存成功当成当前聊天补存成功', str(lg))
    pg.unroute('**/api/chats/save', only_current_fails)
    for _ in range(30):
        if L.floors(NAME) == n0 + 1:
            break
        pg.wait_for_timeout(500)
    C.ok(L.floors(NAME) == n0 + 1, '服务器好了以后，当前聊天照样自动补存上', f'{L.floors(NAME)} / {n0 + 1}')

    # 切聊天、新聊天还在读的时候，上一个聊天的保存才发出来：不能当成新聊天的空保存拦掉
    pg.route('**/api/chats/save', lambda route: route.fulfill(status=200, body='{"ok":true}'))
    L.write_chat('popup-next', N)
    hold = L.Hold(pg, '**/api/chats/get')
    L.ev(pg, "ctx.openCharacterChat('popup-next').catch(() => {});")
    pg.wait_for_function('() => ChatAnchor.state.loading.size > 0', timeout=10000)
    r = L.ev(pg, """const send = async (file, tail) => (await fetch('/api/chats/save', { method: 'POST', body: `{"ch_name":"x","file_name":"${file}","chat":[{}],"avatar_url":"${arg.av}"${tail}}` })).status;
        const out = { len: ctx.chat.length };
        for (const [k, tail] of [['1.19', ',"force":false'], ['1.20', ',"force":false,"new_chat":false'], ['以后', ',"force":false,"new_chat":true,"abc":null,"n":3']]) out[k] = [await send(arg.prev, tail), await send('popup-next', tail)];
        return out;""", {'av': L.CHAR_AVATAR, 'prev': NAME})
    hold.remove()
    L.wait_js(pg, f'ctx.chat.length === {N}')
    pg.unroute('**/api/chats/save')
    C.ok(r == {'len': 0, '1.19': [200, 409], '1.20': [200, 409], '以后': [200, 409]}, '新聊天还在读取时：上一个聊天的保存放行，新聊天的空保存照拦，结尾再加别的开关也认得', str(r))


def main():
    L.require_st()
    OUT.mkdir(exist_ok=True)
    L.patch_settings(first_run=False, ext_enabled=True)
    L.clear_char_chats()
    C = L.Checks('T10 读取失败时只有一个弹窗')
    with sync_playwright() as p:
        b, c = L.launch(p)
        pg = c.new_page()
        con = L.Console(pg)
        L.goto_app(pg, ext=True)
        gid = L.ensure_group(pg, GROUP)
        L.write_group_chat(GROUP, N)
        L.write_chat(NAME, N)
        pg.reload(wait_until='load')
        L.goto_app(pg, ext=True)
        ver = pg.evaluate('async () => (await (await fetch("/version")).json()).pkgVersion')
        print(f'    酒馆 {ver}', flush=True)
        (new_st if tuple(int(x) for x in ver.split('.')[:2]) >= (1, 20) else old_st)(pg, C, gid)
        save_owner(pg, C)
        C.ok(not [t for ty, t in con.lines if ty == 'warning' and '[小锚]' in t], '小锚全程没有输出过警告')
        b.close()
    return C.done()


if __name__ == '__main__':
    sys.exit(main())
