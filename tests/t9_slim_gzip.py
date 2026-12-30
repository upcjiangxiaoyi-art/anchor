"""
t9_slim_gzip.py — 1.2.14 修的两处：瘦身只清真正重复的 swipe 副本；大请求体按实际字节数判断要不要压。
都走页面里真正的函数和真正的请求。

S 瘦身：一楼一种情况（一样 / 不一样 / 结构不对 / swipe_info 里有别处没有的数据），核对计划、预览、一步瘦身、落盘结果，
  以及「算完计划到动手之间楼被改了」。
Z 压缩：阈值上下各一个字节、中英 Emoji 混合、切块正好切在 Emoji 中间、解压后逐字节一致、各种退路、真实服务器落盘。
"""
import gzip
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import stlib as L  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

N = 170           # 酒馆显示最近 100 楼，所以前 70 楼才算副本；最近 50 楼不动
FROM, END = N - 100, N - 50
SAVE = '**/api/chats/save'


def dup(m, **info):
    """给一楼配上酒馆自己会写的那种副本"""
    m['swipe_id'] = 0
    m['swipes'] = [m['mes']]
    m['swipe_info'] = [{'send_date': m['send_date'], 'gen_started': m.get('gen_started'), 'gen_finished': m.get('gen_finished'), 'extra': json.loads(json.dumps(m['extra'])), **info}]
    return m


def cases():
    """(说明, 改法, 算不算重复副本)。改法收到的是一楼已经带正常副本的消息"""
    def ext(where):
        def f(m):
            if where in ('both', 'mes', 'differ'):
                m['extra']['my_ext'] = {'tags': [1, {'a': '图'}]}
            if where in ('both', 'info'):
                m['swipe_info'][0]['extra']['my_ext'] = {'tags': [1, {'a': '图'}]}
            if where == 'differ':
                m['swipe_info'][0]['extra']['my_ext'] = {'tags': [1, {'a': '旧图'}]}
        return f

    def put(**kw):
        return lambda m: m.update(kw)

    def drop(*keys):
        return lambda m: [m.pop(k) for k in keys]

    def info(**kw):
        return lambda m: m['swipe_info'][0].update(kw)

    def info_extra(**kw):
        return lambda m: m['swipe_info'][0]['extra'].update(kw)

    def mes_extra(**kw):
        return lambda m: m['extra'].update(kw)

    return [
        ('副本和正文完全相同', lambda m: None, True),
        ('没有 swipe_info', drop('swipe_info'), True),
        ('没有 swipe_id', drop('swipe_id'), True),
        ('swipe_info 是空数组', put(swipe_info=[]), True),
        ('swipe_info 里是空对象', put(swipe_info=[{}]), True),
        ('扩展的数据两边一样', ext('both'), True),
        ('扩展的数据只在楼里有', ext('mes'), True),
        ('楼里的思维链已经清过，只剩 swipe_info 里那份旧的', info_extra(reasoning='旧的思考', reasoning_duration=1200, reasoning_type='model'), True),
        ('编辑后重数过 token', lambda m: (mes_extra(token_count=12)(m), info_extra(token_count=99)(m)), True),
        ('手动编辑过正文', put(mes='编辑后的正文'), False),
        ('扩展往正文末尾加了一段', lambda m: m.update(mes=m['mes'] + '\n<img src="x">'), False),
        ('只差结尾一个空格', lambda m: m.update(mes=m['mes'] + ' '), False),
        ('swipes 是空数组', put(swipes=[]), False),
        ('swipes 里是 null', put(swipes=[None]), False),
        ('swipes 里是数字', put(swipes=[123]), False),
        ('swipes 里是对象', put(swipes=[{'mes': 'x'}]), False),
        ('swipes 不是数组', put(swipes='不是数组'), None),
        ('swipes 是对象', put(swipes={'0': 'x'}), None),
        ('swipe_id 指到别处', put(swipe_id=1), False),
        ('swipe_id 是字符串', put(swipe_id='0'), False),
        ('swipe_info 比 swipes 多一条', lambda m: m['swipe_info'].append({'extra': {'my_ext': 1}}), False),
        ('swipe_info 不是数组', put(swipe_info={'0': {}}), False),
        ('swipe_info 里是字符串', put(swipe_info=['x']), False),
        ('扩展的数据只在 swipe_info 里有', ext('info'), False),
        ('扩展的数据两边不一样', ext('differ'), False),
        ('扩展在 swipe_info 顶层写了东西', info(my_ext='独一份'), False),
        ('swipe_info 的时间和楼里不一样', info(gen_finished='2020-01-01T00:00:00.000Z'), False),
        ('swipe_info 的 extra 不是对象', info(extra=['x']), False),
        ('正文不是字符串', lambda m: m.update(mes=None, swipes=[None]), False),
    ]


def size(v):
    return len(json.dumps(v, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))


def slim_part(pg, C):
    C.section('S 瘦身：只清真正重复的副本')
    cs = cases()
    msgs = [L.make_msg(i, words=20) for i in range(N)]
    for i in range(N):
        msgs[i]['is_user'] = i == 1  # 几乎全是角色楼，情况好排
        msgs[i]['mes'] = f'第 {i} 楼 English 混排 😀👩‍👩‍👧 「正文」'
    for i, (_, f, _e) in enumerate(cs):
        f(dup(msgs[2 + i]))
    a0 = 2 + len(cs)
    msgs[a0]['swipes'], msgs[a0]['swipe_id'], msgs[a0]['swipe_info'] = [msgs[a0]['mes'], '备选一', '备选二'], 0, [{}, {}, {}]
    # 正文里的 <draw> 被扩展收走了，副本里还留着（和正文不一样）：副本不删，但用户点名要清的 <draw> 照清
    draw = '<draw>\n' + '1girl, rain, ' * 40 + '\n</draw>\n'
    d0 = a0 + 1
    dup(msgs[d0])['swipes'] = [draw + msgs[d0]['mes']]
    r0 = a0 + 2  # 正文被改过、又带思维链：思维链照清，副本留着
    msgs[r0]['extra']['reasoning'] = '想了想'
    dup(msgs[r0])['mes'] = '扩展改过的正文'
    dup(msgs[FROM + 5])           # 酒馆会显示出来、会补回去的楼
    dup(msgs[N - 5])              # 最近 50 楼
    L.write_chat('slim-cases', N, msgs=msgs)
    L.open_chat(pg, 'slim-cases')
    L.wait_snaps(pg, lambda s: s and s[0]['count'] == N)
    # 酒馆只给显示出来的楼（FROM 以后）补副本，前面的应该和写进去的一模一样
    mem = L.ev(pg, 'return JSON.parse(JSON.stringify(ctx.chat));')
    C.ok(mem[:FROM] == json.loads(json.dumps(msgs[:FROM])), 'S1 准备：老楼的数据原样读进来了，酒馆没有改动')

    plan = pg.evaluate('async () => await ChatAnchor.slimPlan({})')
    hit = {t['i'] for t in plan['targets'] if t['dup']}
    for i, (name, _f, exp) in enumerate(cs):
        C.ok((2 + i in hit) == (exp is True), f'S2 {"算重复" if exp is True else "留着不动"}：{name}')
    n_dup = sum(1 for c in cs if c[2] is True)
    n_differ = sum(1 for c in cs if c[2] is False) + 2
    real = sum(size(mem[i]) - size({k: v for k, v in mem[i].items() if k not in ('swipes', 'swipe_info', 'swipe_id')}) for i in hit)
    C.ok(plan['dup']['floors'] == n_dup and plan['dup']['differ'] == n_differ and plan['alt']['floors'] == 1 and plan['alt']['count'] == 2, 'S3 楼数对：重复的、和正文对不上所以留着的、有备选的各归各', str(plan['dup']) + str(plan['alt']))
    C.ok(abs(plan['dup']['bytes'] - real) <= 25 * n_dup, 'S4 预估的字节数和真删掉这些字段少掉的一致（每楼误差只有几个字节的键名）', f"估 {plan['dup']['bytes']} 实 {real}")

    pg.evaluate('() => { ChatAnchor.state.slimHintMin = 1; ChatAnchor.state.slimHint = null; ChatAnchor.open("cur"); }')
    pg.wait_for_selector('.ca-panel [data-act="slim-quick"]', timeout=10000)
    ht = pg.inner_text('.ca-panel [data-slim-hint]')
    pg.evaluate('() => { toastr.remove(); document.querySelector(".ca-panel [data-act=slim-quick]").click(); }')
    pg.wait_for_selector('dialog[open] [data-slim-n="dup"]', timeout=15000)
    dn = pg.inner_text('dialog[open] [data-slim-n="dup"]')
    C.ok(f'重复的 swipe 副本 {n_dup} 楼' in ht and dn.endswith(f'· {n_dup} 楼'), 'S5 「当前」页的提示、瘦身对话框写的楼数都和计划一致', f'{ht} / {dn}')
    L.click_dialog_button(pg, '取消')
    time.sleep(0.4)
    pg.evaluate('() => document.querySelector(".ca-panel [data-act=close]")?.click()')

    # 按上次的选项一步瘦身：确认框里的数字、真正动的楼、落盘的结果都要对得上
    pg.evaluate('() => { SillyTavern.getContext().extensionSettings.chat_anchor.slimLast = { dup: true, reasoning: true, alt: false, tags: "draw" }; window.__q = ChatAnchor.quickSlim(); }')
    pg.wait_for_selector('dialog[open] .ca-list', timeout=15000)
    qt = L.dialog_text(pg)
    C.ok(f'重复的 swipe 副本 {n_dup} 楼' in qt and '思维链 1 楼' in qt and '<draw> 段落 1 楼' in qt, 'S6 一步瘦身的确认框同样只算真正重复的', qt.replace('\n', ' ')[:200])
    before = [None] + L.ev(pg, 'return JSON.parse(JSON.stringify(ctx.chat));')  # 动手前一刻的内容（酒馆给显示出来的楼补的副本也算在内）
    L.click_dialog_button(pg, '开始瘦身')
    r = pg.evaluate('async () => await window.__q')
    after = L.read_chat('slim-cases')
    C.ok(r['saved'] is True and r['applied'] == n_dup + 2 and L.floors('slim-cases') == N, 'S7 瘦身保存成功，楼数不变，动的楼数和计划一致', f"applied={r['applied']} saved={r['saved']}")
    bad = []
    for i in range(N):
        want = dict(before[1 + i])
        if i in hit:
            want = {k: v for k, v in want.items() if k not in ('swipes', 'swipe_info', 'swipe_id')}
        if i == d0:
            want['swipes'] = [want['mes']]
        if i == r0:
            want['extra'] = {}
        if after[1 + i] != want:
            bad.append(i)
    C.ok(not bad, 'S8 落盘逐楼核对：该删的删了，其余每一楼（含对不上的副本、备选、异常数据）一个字没变', str(bad[:5]))
    C.ok(after[1 + r0]['swipes'] == before[1 + r0]['swipes'] and 'reasoning' not in after[1 + r0]['extra'], 'S9 副本和正文不一样的楼：勾了的思维链照清，副本留着')
    C.ok(after[1 + d0]['swipes'] == [after[1 + d0]['mes']], 'S10 留着的副本里有点名要清的标签段落：段落照清，副本本身还在')

    # 算完计划、正在存「瘦身前」快照的那几秒里，扩展改了正文 / 多了一条备选 / 备选被删到只剩一条不一样的
    C.section('S 瘦身：动手前复核')
    for m in msgs:
        for k in ('swipes', 'swipe_info', 'swipe_id'):
            m.pop(k, None)
        m['extra'], m['mes'] = {}, m['mes'] or 'x'
    for i in (10, 11, 12, 13):
        dup(msgs[i])
    msgs[14]['swipes'], msgs[14]['swipe_id'] = [msgs[14]['mes'], '备选甲'], 0
    msgs[15]['swipes'], msgs[15]['swipe_id'] = [msgs[15]['mes'], '备选乙'], 0
    L.write_chat('slim-race', N, msgs=msgs)
    L.open_chat(pg, 'slim-race')
    L.wait_snaps(pg, lambda s: s and s[0]['count'] == N)
    pg.evaluate('() => { delete SillyTavern.getContext().extensionSettings.chat_anchor.slimLast; }')
    r = L.ev(pg, '''const plan = await ChatAnchor.slim({ dryRun: true, dropAlternates: true });
        const real = IDBObjectStore.prototype.put; let hit = 0;
        IDBObjectStore.prototype.put = function (v) { // 存快照的时候动手：这时计划已经算完了
            if (!hit++) {
                ctx.chat[11].mes = '扩展刚改的正文';
                ctx.chat[12].swipes.push('刚生成的备选');
                ctx.chat[15].swipes = ['只剩这条，和正文不一样'];
            }
            return real.apply(this, arguments);
        };
        try { const r = await ChatAnchor.slim({ dropAlternates: true }); return { hit, plan, r }; } finally { IDBObjectStore.prototype.put = real; }''')
    rows = L.read_chat('slim-race')
    p0, r1 = r['plan'], r['r']
    C.ok(r['hit'] > 0 and p0['dup']['floors'] == 4 and p0['alt']['floors'] == 2, 'S11 准备：计划里是 4 楼副本、2 楼备选，改动发生在计划之后', str((r['hit'], p0['dup'], p0['alt'])))
    C.ok(rows[1 + 11]['mes'] == '扩展刚改的正文' and rows[1 + 11]['swipes'] == [msgs[11]['swipes'][0]] and rows[1 + 12]['swipes'][1:] == ['刚生成的备选'] and rows[1 + 15]['swipes'] == ['只剩这条，和正文不一样'],
         'S12 计划之后才变的楼一律留着')
    C.ok(all('swipes' not in rows[1 + i] for i in (10, 13, 14)), 'S13 没变的楼照常清')
    C.ok(r1['applied'] == 3 and r1['dup']['floors'] == 2 and r1['alt']['floors'] == 1 and r1['alt']['count'] == 1 and r1['bytes'] == r1['dup']['bytes'] + r1['alt']['bytes'] and 0 < r1['bytes'] < p0['bytes'],
         'S14 报告的楼数和字节数减掉了没动的那些', str((r1['applied'], r1['dup'], r1['alt'], r1['bytes'], p0['bytes'])))
    r = L.ev(pg, '''const m = ctx.chat[20]; m.swipes = [m.mes]; m.swipe_id = 0; const real = IDBObjectStore.prototype.put; let n = 0, saves = 0;
        IDBObjectStore.prototype.put = function () { if (!n++) m.mes += '变'; return real.apply(this, arguments); };
        const w = ChatAnchor.state.watch.saves;
        try { const r = await ChatAnchor.slim({}); return [r.applied, r.bytes, r.dup.floors, ChatAnchor.state.watch.saves - w]; } finally { IDBObjectStore.prototype.put = real; }''')
    C.ok(r == [0, 0, 0, 0], 'S15 唯一可清的那楼也变了：什么都不动，也不白传一次', str(r))


# 用真正的 fetch 发一个「保存」请求（一个不存在的聊天），路由替服务器答话并记下收到的字节
SEND = '''async ({ text, repeat, pad, total, opts }) => {
    const head = '{"ch_name":"x","file_name":"zz","chat":[{"mes":"', tail = '"}],"avatar_url":"zz.png"}';
    let body = head + (pad || '') + text.repeat(repeat) + tail;
    if (total) { const n = new TextEncoder().encode(body).length; body = head + (pad || '') + text.repeat(repeat) + 'a'.repeat(total - n) + tail; }
    window.__body = body;
    const r = await fetch('/api/chats/save', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Mark': 'kept' }, body, cache: 'no-cache', ...(opts || {}) });
    return { status: r.status, chars: body.length, bytes: new TextEncoder().encode(body).length };
}'''


class Sink:
    """假服务器：记下每个保存请求的原始字节，按 reply(gz) 的返回值答话"""

    def __init__(self, pg, reply=None):
        self.pg, self.calls, self.reply = pg, [], reply or (lambda gz: (200, '{"ok":true}'))
        pg.route(SAVE, self._h)

    def _h(self, route, request):
        buf = request.post_data_buffer or b''
        gz = buf[:2] == b'\x1f\x8b'
        self.calls.append({'gz': gz, 'buf': buf, 'enc': request.headers.get('content-encoding'), 'mark': request.headers.get('x-mark'), 'type': request.headers.get('content-type')})
        status, body = self.reply(gz)
        route.fulfill(status=status, content_type='application/json', body=body)

    def last(self):
        c = self.calls[-1]
        return c['gz'], (gzip.decompress(c['buf']) if c['gz'] else c['buf'])

    def close(self):
        self.pg.unroute(SAVE, self._h)


def gzip_part(pg, C):
    C.section('Z 压缩：按实际字节数判断，解压后一字不差')
    s = Sink(pg)
    setlim = lambda n: pg.evaluate('n => { ChatAnchor.state.gzipAbove = n; ChatAnchor.state.gzipBroken = false; }', n)
    want = lambda: pg.evaluate('() => window.__body').encode('utf-8')
    MIX = '她说：hello 😀👩‍👩‍👧é'
    LIM = 30000
    setlim(LIM)
    for name, text in (('纯英文', 'hello world '), ('纯中文', '窗外的雨声'), ('纯 Emoji', '😀🌧️'), ('中英 Emoji 混合', MIX)):
        n1 = len(text.encode('utf-8'))
        got = []
        for total in (LIM - 1, LIM, LIM + 1):
            r = pg.evaluate(SEND, {'text': text, 'repeat': (LIM - 200) // n1, 'total': total})
            gz, raw = s.last()
            got.append((r['bytes'] == total, gz, raw == want()))
        C.ok(got == [(True, False, True), (True, True, True), (True, True, True)], f'Z1 {name}：差 1 字节到阈值不压，正好到和超过就压；收到的内容都和原请求体一致', str(got))
    C.ok(s.calls[-1]['enc'] == 'gzip' and s.calls[-1]['mark'] == 'kept' and s.calls[-1]['type'] == 'application/json', 'Z2 压缩后带 Content-Encoding: gzip，原来的请求头都还在', str({k: s.calls[-1][k] for k in ('enc', 'mark', 'type')}))

    setlim(4 * 1048576)
    r = pg.evaluate(SEND, {'text': '窗外的雨声渐渐小了下去。', 'repeat': 250000})
    gz, raw = s.last()
    C.ok(r['chars'] < 4 * 1048576 < r['bytes'] and gz and raw == want(), 'Z3 默认阈值：约 9 MB 的纯中文（字数不到 4M）会压，解压后一致', f"{r} gz={gz}")
    got = []
    for total in (4 * 1048576 - 1, 4 * 1048576):
        pg.evaluate(SEND, {'text': 'hello world ', 'repeat': 300000, 'total': total})
        got.append(s.last()[0])
    C.ok(got == [False, True], 'Z4 默认阈值：纯英文 4 MB 差 1 字节不压、正好 4 MB 就压', str(got))

    setlim(1000)
    ok = []
    for pad in ('', 'a', 'ab', 'abc'):  # 错开对齐，保证总有几种把 Emoji 切在块边上
        pg.evaluate(SEND, {'text': '😀', 'repeat': 300000, 'pad': pad})
        gz, raw = s.last()
        ok.append(gz and raw == want())
    C.ok(all(ok), 'Z5 60 万个字的 Emoji 分块压缩，块边落在 Emoji 中间也不切坏', str(ok))
    half = L.ev(pg, '''const send = async on => { ctx.extensionSettings.chat_anchor.gzipSaves = on; await fetch('/api/chats/save', { method: 'POST', body: '{"x":"' + '\\ud83d断\\ude00'.repeat(90000) + '\\ud83d' + '"}' }); };
        await send(true); await send(false); ctx.extensionSettings.chat_anchor.gzipSaves = true;''')
    a, b = s.calls[-2], s.calls[-1]
    C.ok(half is None and a['gz'] and not b['gz'] and gzip.decompress(a['buf']) == b['buf'], 'Z6 坏掉的半个 Emoji：压缩发和浏览器原样发，服务器收到的字节一样')

    setlim(4 * 1048576)
    n = L.ev(pg, '''const B = window.Blob, E = TextEncoder.prototype.encode; let blobs = 0, enc = 0; const mine = x => typeof x === 'string' && x.startsWith('aaaa'); // 只数这几个请求体的，页面里别的代码也在用编码器
        window.Blob = class extends B { constructor(...a) { super(...a); if (mine(a[0]?.[0])) blobs++; } }; TextEncoder.prototype.encode = function (...a) { if (mine(a[0])) enc++; return E.apply(this, a); };
        const send = body => fetch('/api/chats/save', { method: 'POST', body }); const out = [];
        try { for (const len of [1000, 1398100, 1500000, 4194304]) { blobs = enc = 0; await send('a'.repeat(len)); out.push([blobs, enc > 0]); } } finally { window.Blob = B; TextEncoder.prototype.encode = E; }
        return out;''')
    C.ok(n == [[0, False], [0, False], [1, False], [0, True]], 'Z7 小请求只看字数，不额外编码；只有字数夹在中间的才数一次字节；明显超过的直接压', str(n))

    C.section('Z 压缩：退路')
    setlim(1000)
    send = lambda: pg.evaluate(SEND, {'text': MIX, 'repeat': 20000})
    for name, js in (('压缩器建不起来', 'throw new Error("no")'), ('压到一半出错', 'let n = 0; return new TransformStream({ transform(c, ctrl) { if (++n > 2) throw new Error("mid"); ctrl.enqueue(c); } })')):
        pg.evaluate('js => { window.__CS = window.CompressionStream; window.CompressionStream = new Function(js); }', js)
        k = len(s.calls)
        r = send()
        gz, raw = s.last()
        pg.evaluate('() => { window.CompressionStream = window.__CS; }')
        C.ok(r['status'] == 200 and len(s.calls) == k + 1 and not gz and raw == want(), f'Z8 {name}：原样发出，内容一致')
    setlim(600000)
    pg.evaluate('() => { window.__B = window.Blob; window.Blob = function () { throw new Error("oom"); }; }')
    k = len(s.calls)
    r = send()
    pg.evaluate('() => { window.Blob = window.__B; }')
    C.ok(r['status'] == 200 and r['chars'] < 600000 < r['bytes'] and len(s.calls) == k + 1 and s.last() == (False, want()), 'Z8 连字节都数不出来（内存不够）：原样发出，保存不会因此失败', str(r))
    setlim(1000)
    s.reply = lambda gz: (400, '{"error":"integrity"}')
    k = len(s.calls)
    r = send()
    C.ok(r['status'] == 400 and len(s.calls) == k + 1 and pg.evaluate('() => ChatAnchor.state.gzipBroken') is False, 'Z9 完整性错误：不重发、不当成服务器不认压缩，交给酒馆自己处理')
    s.reply = lambda gz: (415, '{}') if gz else (200, '{"ok":true}')
    k = len(s.calls)
    r = send()
    C.ok(r['status'] == 200 and [c['gz'] for c in s.calls[k:]] == [True, False] and s.last()[1] == want(), 'Z10 服务器不认压缩（415）：马上原样重发，内容一致')
    send()
    C.ok(s.calls[-1]['gz'] is False and pg.evaluate('() => ChatAnchor.state.gzipBroken') is True, 'Z11 之后这次会话不再压')
    s.reply = lambda gz: (200, '{"ok":true}')
    setlim(1000)
    k = len(s.calls)
    pg.evaluate('''async () => { const send = i => fetch('/api/chats/save', { method: 'POST', body: '{"n":' + i + ',"t":"' + String(i).repeat(400000) + '雨"}' }); await Promise.all([1, 2, 3].map(send)); }''')
    got = sorted(gzip.decompress(c['buf']) for c in s.calls[k:])
    C.ok(got == [('{"n":%d,"t":"%s雨"}' % (i, str(i) * 400000)).encode() for i in (1, 2, 3)], 'Z12 几个保存同时在压，各自的内容不串')
    s.close()

    C.section('Z 压缩：真实服务器落盘')
    setlim(4 * 1048576)
    msgs = [L.make_msg(i, text=f'第 {i} 楼 😀 ' + '窗外的雨声渐渐小了下去。' * 1700) for i in range(100)]
    path = L.write_chat('big-cn', 100, msgs=msgs)
    L.open_chat(pg, 'big-cn')
    L.wait_snaps(pg, lambda x: x and x[0]['count'] == 100)
    chars = L.ev(pg, 'return JSON.stringify(ctx.chat).length;')
    spy = L.Spy(pg, SAVE)
    L.ev(pg, 'ctx.chat[50].mes += " 改了一下 🌧️"; await ctx.saveChat();')
    call = spy.calls[-1]
    spy.remove()
    mem = L.ev(pg, 'return JSON.parse(JSON.stringify(ctx.chat));')
    rows = L.read_chat('big-cn')
    C.ok(chars < 4 * 1048576 < path.stat().st_size and call['gzip'] and rows[1:] == mem and rows[1 + 50]['mes'].endswith('改了一下 🌧️'),
         'Z13 字数不到 4M、实际 9 MB 的中文聊天：压缩后发给真服务器，存进文件的每一楼和内存里一致', f"chars={chars} size={path.stat().st_size} gz={call['gzip']} len={call['len']}")


def main():
    L.require_st()
    L.patch_settings(first_run=False, ext_enabled=True)
    L.clear_char_chats()
    C = L.Checks('T9 重复副本判断 / 压缩阈值')
    with sync_playwright() as p:
        b, c = L.launch(p)
        pg = c.new_page()
        con = L.Console(pg)
        L.goto_app(pg, ext=True)
        L.select_char(pg)
        slim_part(pg, C)
        gzip_part(pg, C)
        warns = [t for ty, t in con.lines if ty == 'warning' and '[小锚]' in t and '压缩保存请求失败，原样发送' not in t]
        errs = [e for e in con.errors if 'Internal S' not in e]  # 酒馆连不上 AI Horde 时的 500，和 t3 一样排除
        C.ok(not warns and not errs, '全程没有意外的警告和页面错误（horde 的 500 除外）', str(warns[:3] + errs[:3]))
        b.close()
    return C.done()


if __name__ == '__main__':
    sys.exit(main())
