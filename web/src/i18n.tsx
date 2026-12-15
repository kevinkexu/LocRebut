import { createContext, useContext } from 'react'
import { LS } from './ui'

export type Lang = 'en' | 'zh' | 'ja'
export const LANGS: { id: Lang; name: string }[] = [{ id: 'en', name: 'English' }, { id: 'zh', name: '简体中文' }, { id: 'ja', name: '日本語' }]

export type Settings = {
  lang: Lang; theme: 'system' | 'light' | 'dark'; size: 's' | 'm' | 'l'; width: 'narrow' | 'normal' | 'wide'
  sendKey: 'enter' | 'mod'; showScore: boolean; showPanel: boolean; precOpen: number
}
export const DEFAULTS: Settings = { lang: 'en', theme: 'light', size: 'm', width: 'normal', sendKey: 'enter', showScore: true, showPanel: true, precOpen: 2 }
export const detectLang = (): Lang => { const n = (navigator.language || 'en').toLowerCase(); return n.startsWith('zh') ? 'zh' : n.startsWith('ja') ? 'ja' : 'en' }
export const loadSettings = (): Settings => ({ ...DEFAULTS, lang: detectLang(), ...(LS.get('rd.settings') || {}) })

type Dict = Record<string, string>
const en: Dict = {
  greeting: 'What did the reviewer say?',
  phReview: 'Paste the reviewer’s comment', 
  revisedDraft: 'Revised draft reply', reviewLabel: 'Reviewer comments', send: 'Send', stop: 'Stop', newChat: 'New chat',
  today: 'Today', prev7: 'Previous 7 days', older: 'Older', 
  openSide: 'Open sidebar', closeSide: 'Close sidebar', delChat: 'Delete chat', delConfirm: 'Delete this chat?', delYes: 'Delete', cancel: 'Cancel', settings: 'Settings',
  searchChats: 'Search chats', noChats: 'No chat matches.', rename: 'Rename', delSure: 'Confirm delete', chatMenu: 'Chat options',
  stopped: 'Stopped.', failed: 'Something went wrong: {e}', retry: 'Retry',
  diag: "Coverage and Citation Verification", band_low: "Hard to move", band_mid: "Average", band_high: "Open to change", st_resolved: "Addressed", st_partial: "Partial", st_unresolved: "Unaddressed", f_vague_promise: "promise only", f_points_to_section: "only points to a section", f_no_numbers: "no numbers", f_defensive: "defensive", f_no_new_baseline: "requested experiment missing", dQuote: "Where your draft answers it", dNoQuote: "No passage in your draft answers this.", dFailed: "Coverage and citation verification could not be computed for this run.",
  noGaps: 'No coverage gaps found in this draft.', 
  stRaised: "Score increased", stKept: 'Score kept', stLowered: 'Score lowered', viewReview: 'Read the reviewer’s full review', hideReview: 'Hide the full review', viewThread: 'Read the full reply and discussion', hideThread: 'Hide the discussion', loadFail: 'Could not load the original text right now.', noThread: 'No replies recorded under this review.', finalRating: 'Final recorded rating', who_authors: 'Authors', who_reviewer: "Simulated Reviewer", who_ac: "Area Chair", who_other: 'Other', allN: 'All {n}', showMore2: 'Show {n} more', precedents: 'Precedents', showMore: "Show {n} more", showFewer: 'Show fewer',
  moves: 'Moves', openreview: 'OpenReview',
  holds: "Maintain Score", softens: "Raise Score", na: 'n/a', more: 'more', less: 'less',
  skeptic: 'Rigor reviewer', pragmatist: 'Responsiveness reviewer', bigpicture: 'Contribution reviewer',
  searchModels: 'Search models', searchN: 'Search {n} models', noModel: 'No model matches.', notRunning: 'not running', recent: 'Recent', starred: 'Starred',
  star: 'Star', unstar: 'Unstar', moreN: '{n} more. Keep typing to narrow it down.', useAsId: 'Use “{m}” as the model id',
  connect: 'Connect an endpoint', changeEp: 'Change endpoint', chooseModel: 'Choose a model', model: 'Model',
  epTitle: 'Connect an endpoint', epDesc: 'Any OpenAI-compatible server. Its model list fills the search.', back: 'Back',
  baseUrl: 'Base URL', apiKey: 'API key', apiKeyPh: 'Optional for local servers', remember: 'Remember the key in this browser', show: 'Show', hide: 'Hide',
  fetchModels: 'Fetch models', fetching: 'Fetching…', typeId: 'I will type the model id instead', needUrl: 'Enter a base URL first.',
  noList: 'The endpoint lists no models. Type a model id in the search box instead.', unreachable: 'Could not reach the endpoint: {e}', found: '{n} models found.',
  stSettings: 'Settings', general: 'General', appearance: 'Appearance', chat: 'Chat', data: 'Data', shortcuts: 'Shortcuts', about: 'About',
  language: 'Language', 
  theme: 'Theme', themeSystem: 'System', themeLight: 'Light', themeDark: 'Dark',
  fontSize: 'Text size', sizeS: 'Small', sizeM: 'Medium', sizeL: 'Large', width: 'Content width', wNarrow: 'Narrow', wNormal: 'Standard', wWide: 'Wide',
  sendKey: 'Send with', sendEnter: 'Enter (Shift+Enter for a new line)', sendMod: 'Ctrl/Cmd+Enter (Enter for a new line)',
  showPanel: "Show the Outcome Prediction card", 
  precOpen: 'Precedents shown at first', exportAll: 'Export all chats', exportMd: 'Export as Markdown',
  clearChats: 'Delete all chats', clearKey: 'Forget saved API key', done2: 'Done',
  sc_send: 'Send', sc_nl: 'New line', sc_new: 'New chat', sc_side: 'Toggle sidebar', sc_model: 'Choose model', sc_concern: 'Jump to concern (1–9)', sc_close: 'Close a panel',
  aboutText: 'Rebuttal Dojo is a research system demonstration. It finds how authors answered similar concerns in accepted papers and flags coverage gaps in your draft. It never writes your reply.',
  editRerun: 'Edit and re-run', addKey: 'Add API key', keyHint: 'This endpoint needs an API key to run a model. Listing models is public, running one is not.', keyWarn: 'Model list loaded. Running a model here needs an API key.', version: 'Version', copied: 'Copied', copy: 'Copy', exportChat: 'Export chat', scrollDown: 'Latest',
  yesterday: "Yesterday", phFollow: "Revise your reply", draftPh: "Paste your draft reply", draftReply: "Your reply draft", panel: 'Simulated reviewers', hold: "{h} of {m} maintain score", stillHold: "{h}/{m} maintain score", dRate: "Score-increase rate {p}%", dCoverMain: "{r} of {n} addressed", dHasSubst: 'Substantive reply', dNoSubst: "No better than a thank-you", vs_better: "Stronger than last draft", vs_even: "About the same as last draft", vs_worse: "Weaker than last draft", refN: 'Precedent {n}', stUnknown: "No score record", viewSource: "Source", hideSource: "Hide", showScore: "Show coverage and citation verification", showScoreD: "", showPanelD: "", exportD: "", clearKeyD: "", clearChatsD: "This cannot be undone.", s1: "Reading the review", s2: 'Retrieving precedents', s3: "Predicting the outcome", s4: 'Verifying the draft',
  keyTitle: 'Your OpenRouter API key', keyText: 'Runs are billed to your own key. It stays in this browser and is sent only with your requests.', keySave: 'Save', keyGet: 'Get a key from OpenRouter',
  metaReview: "Area Chair",
  badgeAnswered: "Addressed", badgePartly: "Partially addressed", badgeNot: "Unaddressed", paperPassages: 'Paper passages ({n})', pageN: 'p. {n}',
  paperPdf: 'Paper PDF (required)', paperHint: 'Add your paper PDF to start', parsing: 'Parsing the paper…', parsedMineru: 'Full parse with MinerU', parsedPypdf: 'Text-only parse: tables and figures are not read', msCounts: '{n} passages', msFail: 'Could not parse the PDF: {e}', msRemove: 'Change PDF', needReview: 'the review', needDraft: 'your draft reply', needPaper: 'the paper PDF', missing: 'Still needed: {x}', msUsed: 'Paper', acProb: "Score-increase probability {p}%", acDelta: '{d} pp vs R{n}',
  res_fully_resolved: 'Fully resolved', res_partially_resolved: 'Partially resolved', res_partially_resolved_or_unresolved: 'Partially resolved or unresolved',
  draftN: "Draft {n}",
  rounds: "Revision Rounds", roundsSub: 'Each revision reruns the grounding check and the readiness critic, which reads the earlier rounds.', verdict: "Outcome Prediction", judgeMode: 'Prediction method', judgeModeSub: 'Who judges whether the reply is ready. Best first.', judgeBy: "Outcome Prediction", modeDefault: 'Default', memTitle1: "The prediction reads Round {n}", memJump1: "See the prediction", showCrew: 'Show the committee ({n} members)', crewOne: 'Reviewer: {s}', expand: 'Expand', tag_Rehearsal: 'Rehearsal', pdfOnly: 'Only PDF files can be uploaded. Export the paper as a PDF.', pdfTooBig: 'This PDF is larger than 20 MB.', sevHead_major: "Major concerns · {r} of {n} addressed", sevHead_minor: "Minor concerns · {r} of {n} addressed", sevHead_other: 'Other concerns', sevMinor: 'Minor', roundN: 'Round {n}', roundShort: 'R{n}', latest: 'Latest', roundFailed: 'Failed',
  answeredOf: "{r}/{n} addressed", raisePct: "{p}% increase", raiseTip: "Score-increase probability: the estimated chance that this reviewer raises the score after the discussion. It is not the chance of acceptance.",
  ptrMissingShort: 'Cites a location not in the paper', ptrMissing: '{x} not in the paper', ptrUnknown: '{x}: not checkable in a text-only parse', ptrFound: '{x} verified',
  ptrMissingTip: 'The reply points here, but the submitted paper has no such location.', ptrUnknownTip: 'A text-only parse does not read tables and figures, so this location cannot be checked.', ptrFoundTip: 'The submitted paper has this location.',
  replyCites: 'Your reply cites', textOnlyNote: 'Text-only parse: tables and figures are not read, so pointers to them are not checked. The built-in examples use a full MinerU parse.',
  tracking: 'Tracking the same {n} concerns across rounds', inYourPaper: 'In your paper', morePassages: '{n} more passages', precSame: 'Same as Round 1',
  roundReply: 'Round {n} reply', replyForRound: 'Your reply for Round {n}', runRound: 'Run Round {n}', editToRun: 'Edit the reply to run Round {n}',
  trySample: "Try the authors' real reply as Round {n}", resetTo: 'Reset to the Round {n} reply', viewingRound: 'Viewing Round {n} · the editor holds your next reply', jumpLatest: 'Jump to latest',
  src_demo: 'a first draft written for this demo, not the authors\' text', src_authors: "the authors' real reply on OpenReview",
  demoDraftNote: "This first draft was written for the demo. It is not the authors' text; their real reply is offered as Round 2.",
  examplesNote: 'Examples are real ICLR 2023 reviews with the submitted PDF. Precedents from the same paper are left out.',
  anc_table: '{n} tables', anc_table1: '{n} table', anc_figure1: '{n} figure', anc_section1: '{n} section', sh_resolved: "Addressed", sh_partial: "Partially", sh_unresolved: "Unaddressed", flipTip: 'Change since the previous round', anc_figure: '{n} figures', anc_section: '{n} sections', memTitle: 'Reviewers remember Round {n}', memJump: 'See reviewers', paperAt: 'Paper · p. {n}', viewingHint: 'the editor holds your next reply', quoteMore: 'Show all',
  vw_fully_resolved: "The main concerns look addressed.", vw_partially_resolved: "Some important concerns still look open.", vw_partially_resolved_or_unresolved: "The main concerns look unresolved.", vw_none: "No verdict.", whyOpen: "Coverage and citation verification still finds {o} of {n} concerns not fully addressed.", pk_section: "Section {x}", pk_table: "Table {x}", pk_figure: "Figure {x}", pk_equation: "Eq. {x}", pk_theorem: "Theorem {x}", pk_algorithm: "Algorithm {x}", err_notPdf: "This file is not a PDF. Upload the paper as a PDF file.", err_damaged: "This PDF looks truncated or damaged. Export it again and retry.", err_unreadable: "This PDF could not be read. Export it again and retry.", err_encrypted: "This PDF is password-protected. Upload an unprotected copy.", err_noPages: "This PDF has no pages.", err_tooManyPages: "This PDF has {n} pages. The limit is {m}; upload the paper without long supplementary material.", err_busy: "The server is busy reading other papers. Retry in a minute.", err_slow: "Reading this PDF took too long. Try a smaller file.", err_empty: "The upload was empty.", err_tooBig: "This PDF is larger than {n} MB.", err_cut: "The upload was cut off. Retry.", err_rate: "Too many uploads in a short time. Wait a few minutes and retry.", err_noText: "No text could be read from this PDF. Scanned PDFs without a text layer are not supported.", err_key: "The endpoint rejected the key ({c}). Check the API key.", err_404: "The endpoint answered 404. Check the base URL (it usually ends in /v1) and the model name.", err_400: "The endpoint rejected the request (400): {x}", err_429: "The endpoint is rate limiting (429). Try again in a moment.", err_reach: "Cannot reach the endpoint. Check the base URL and that the server is running.", ct_weak_or_unfair_baselines: "Weak baselines", ct_missing_baselines: "Missing baselines", ct_small_or_insignificant_gain: "Small gain", ct_missing_ablation: "Missing ablation", ct_insufficient_experiments_or_scale: "Limited experiments", ct_limited_benchmarks_or_generalization: "Generalization", ct_novelty_incremental: "Novelty", ct_theory_rigor_or_strong_assumptions: "Theory", ct_narrow_scope_or_applicability: "Narrow scope", ct_efficiency_or_cost: "Efficiency", ct_reproducibility_or_missing_details: "Reproducibility", ct_evaluation_protocol_or_metric: "Evaluation", ct_data_contamination_or_leakage: "Contamination", ct_statistical_significance_or_variance: "Significance", ct_llm_judge_or_human_eval_reliability: "Judge reliability", ct_missing_related_work: "Related work", ct_clarity_or_writing: "Clarity", ct_unclear_motivation: "Motivation", ct_limitations_or_ethics: "Limitations", ct_other: "Other",
  ppDelta: '{d} pp', chatHistory: 'Chat history',
}
const zh: Dict = {
  greeting: '审稿人说了什么？',
  phReview: '粘贴审稿人的意见', 
  revisedDraft: '修改后的回复草稿', reviewLabel: '审稿意见', send: '发送', stop: '停止', newChat: '新对话',
  today: '今天', prev7: '过去 7 天', older: '更早', 
  openSide: '打开侧栏', closeSide: '收起侧栏', delChat: '删除对话', delConfirm: '删除这个对话？', delYes: '删除', cancel: '取消', settings: '设置',
  searchChats: '搜索对话', noChats: '没有匹配的对话。', rename: '重命名', delSure: '确认删除', chatMenu: '对话操作',
  stopped: '已停止。', failed: '出错了：{e}', retry: '重试',
  diag: "覆盖与引用核验", band_low: "偏难说动", band_mid: "一般", band_high: "有松动空间", st_resolved: "已回应", st_partial: "部分回应", st_unresolved: "未回应", f_vague_promise: "只有承诺", f_points_to_section: "只让人去看某节", f_no_numbers: "没给数字", f_defensive: "语气防御", f_no_new_baseline: "要的实验没补", dQuote: "你草稿里回应它的原话", dNoQuote: "草稿里没有回应这条的段落。", dFailed: "本次未能完成覆盖与引用核验。",
  noGaps: '这份草稿没有发现覆盖缺口。', 
  stRaised: '上调了分数', stKept: '维持原分', stLowered: '下调了分数', viewReview: '查看这位审稿人的全部意见', hideReview: '收起全部意见', viewThread: '查看作者的完整回复和后续讨论', hideThread: '收起讨论', loadFail: '原文暂时取不到。', noThread: '这份审稿下面没有记录到回复。', finalRating: '记录里的最终评分', who_authors: '作者', who_reviewer: "模拟审稿人", who_ac: '领域主席', who_other: '其他', allN: '全部 {n} 条', showMore2: '再显示 {n} 条', precedents: '先例', showMore: "再显示 {n} 条", showFewer: '收起',
  moves: '策略', openreview: 'OpenReview',
  holds: "维持分数", softens: "提高分数", na: '无', more: '展开', less: '收起',
  skeptic: '严谨性审稿人', pragmatist: '回应性审稿人', bigpicture: '贡献审稿人',
  searchModels: '搜索模型', searchN: '在 {n} 个模型中搜索', noModel: '没有匹配的模型。', notRunning: '未运行', recent: '最近使用', starred: '已收藏',
  star: '收藏', unstar: '取消收藏', moreN: '还有 {n} 个，继续输入以缩小范围。', useAsId: '把“{m}”当作模型 ID 使用',
  connect: '连接端点', changeEp: '更换端点', chooseModel: '选择模型', model: '模型',
  epTitle: '连接端点', epDesc: '任何兼容 OpenAI 接口的服务。它的模型列表会出现在搜索里。', back: '返回',
  baseUrl: '接口地址', apiKey: 'API 密钥', apiKeyPh: '本地服务可留空', remember: '在此浏览器中记住密钥', show: '显示', hide: '隐藏',
  fetchModels: '获取模型列表', fetching: '获取中…', typeId: '我自己输入模型 ID', needUrl: '请先填写接口地址。',
  noList: '该端点没有列出模型，请在搜索框里直接输入模型 ID。', unreachable: '无法连接该端点：{e}', found: '找到 {n} 个模型。',
  stSettings: '设置', general: '通用', appearance: '外观', chat: '对话', data: '数据', shortcuts: '快捷键', about: '关于',
  language: '语言', 
  theme: '主题', themeSystem: '跟随系统', themeLight: '浅色', themeDark: '深色',
  fontSize: '文字大小', sizeS: '小', sizeM: '中', sizeL: '大', width: '内容宽度', wNarrow: '窄', wNormal: '标准', wWide: '宽',
  sendKey: '发送方式', sendEnter: 'Enter 发送（Shift+Enter 换行）', sendMod: 'Ctrl/Cmd+Enter 发送（Enter 换行）',
  showPanel: "显示结果预测", 
  precOpen: '先例默认展开条数', exportAll: '导出全部对话', exportMd: '导出为 Markdown',
  clearChats: '删除全部对话', clearKey: '清除已保存的 API 密钥', done2: '完成',
  sc_send: '发送', sc_nl: '换行', sc_new: '新对话', sc_side: '开关侧栏', sc_model: '选择模型', sc_concern: '跳到第几条关切（1–9）', sc_close: '关闭面板',
  aboutText: 'Rebuttal Dojo 是一个研究系统演示。它检索已录用论文里的作者如何回应相似的审稿关切，并指出你草稿里的缺口，不会替你写回复。',
  editRerun: '编辑后重新分析', addKey: '添加 API 密钥', keyHint: '这个端点需要 API 密钥才能运行模型。列出模型是公开的，运行模型不是。', keyWarn: '模型列表已获取。在这里运行模型需要 API 密钥。', version: '版本', copied: '已复制', copy: '复制', exportChat: '导出对话', scrollDown: '回到最新',
  yesterday: "昨天", phFollow: "修改你的回复", draftPh: "粘贴你的回复草稿", draftReply: "你的回复草稿", panel: '模拟审稿人', hold: "{m} 人中 {h} 人维持分数", stillHold: "{m} 人中 {h} 人维持分数", dRate: "加分率 {p}%", dCoverMain: "已回应 {r} / {n}", dHasSubst: '实质性回复', dNoSubst: "和客套话差不多", vs_better: "比上一版扎实", vs_even: "和上一版差不多", vs_worse: "不如上一版", refN: '先例 {n}', stUnknown: "分数无记录", viewSource: "原文", hideSource: "收起", showScore: "显示覆盖与引用核验", showScoreD: "", showPanelD: "", exportD: "", clearKeyD: "", clearChatsD: "删除后无法恢复。", s1: "正在读审稿意见", s2: '检索先例', s3: "正在预测结果", s4: '核验草稿',
  'ex:Missing baselines': '缺强基线', 'ex:Small gain and clarity': "提升不显著与清晰度", 'ex:Novelty challenge': '质疑创新性',
  keyTitle: '填入你的 OpenRouter 密钥', keyText: "费用记在你自己的密钥上。密钥仅保留在这个浏览器里，只随你的请求发送。", keySave: '保存', keyGet: '到 OpenRouter 获取密钥',
  metaReview: "领域主席",
  badgeAnswered: '已回应', badgePartly: '部分回应', badgeNot: '未回应', paperPassages: '论文相关段落（{n}）', pageN: '第 {n} 页',
  paperPdf: '论文 PDF（必填）', paperHint: '先上传论文 PDF', parsing: '正在解析论文…', parsedMineru: '已用 MinerU 解析', parsedPypdf: "纯文本解析：未读取表格和图", msCounts: '{n} 个段落', msFail: '无法解析 PDF：{e}', msRemove: '更换', needReview: '审稿意见', needDraft: '回复草稿', needPaper: '论文 PDF', missing: '还缺：{x}', msUsed: '论文', acProb: "加分概率 {p}%", acDelta: '较第 {n} 轮 {d} 个百分点',
  res_fully_resolved: '完全解决', res_partially_resolved: '部分解决', res_partially_resolved_or_unresolved: '部分解决或未解决',
  draftN: "第 {n} 版",
  rounds: "修改轮次", roundsSub: '每改一版就重新核查、重新判断，判断时会读前几轮。', verdict: "结果预测", judgeMode: '预测方法', judgeModeSub: '由谁判断这一稿是否准备好，最好的排在前面。', judgeBy: "结果预测", modeDefault: '默认', memTitle1: "预测参考了第 {n} 轮", memJump1: "看结果预测", showCrew: "展开委员会（{n} 位成员）", crewOne: '审稿人：{s}', expand: '展开', ptrMissingTip: '回复提到了这里，但投稿版论文里没有这个位置。', ptrUnknownTip: '纯文本解析读不到表格和图，这个位置没法核对。', ptrFoundTip: '投稿版论文里有这个位置。', anc_table1: '{n} 张表', anc_figure1: '{n} 张图', anc_section1: '{n} 个小节', viewingHint: '编辑框里是你的下一版回复', tag_Rehearsal: '彩排', mdoc_outcome_judge: '读论文、审稿意见、你的回复和 Dojo 的逐条覆盖与引用核验，预测审稿人是否满意。', mdoc_whole_paper: '只读论文、审稿意见和你的回复，不看 Dojo 的覆盖与引用核验。', mdoc_calibrated_panel: '看一场模拟答辩：一位成员扮演你的审稿人，一位替你说话，领域主席拍板。评判偏严。', mdoc_agentreview: '模拟审稿人按 AgentReview 的流程扮演原审稿人，看过你的回复后更新审稿意见和打分。', mdoc_liang: '一位模拟审稿人结合你的回复把论文重读一遍，写出更新后的审稿意见。', pdfOnly: '只能上传 PDF 文件，请把论文导出成 PDF。', pdfTooBig: '这个 PDF 超过 20 MB。', sevHead_major: '主要问题 · 已回应 {r} / {n}', sevHead_minor: '次要问题 · 已回应 {r} / {n}', sevHead_other: '其他问题', sevMinor: '次要', roundN: '第 {n} 轮', roundShort: '第{n}轮', latest: '最新', roundFailed: '失败',
  answeredOf: '{r}/{n} 已回应', raisePct: "加分 {p}%", raiseTip: "加分概率：估计这位审稿人讨论后上调分数的概率，不是论文被接收的概率。",
  ptrMissingShort: '引用了论文里没有的位置', ptrMissing: '论文里没有 {x}', ptrUnknown: '{x}：纯文本解析无法核对', ptrFound: '{x} 已核实',
  replyCites: '回复引用了', textOnlyNote: '纯文本解析读不到表格和图，指向它们的引用不做核对。内置样例用的是 MinerU 完整解析。',
  tracking: '各轮跟踪同样的 {n} 条质疑', inYourPaper: '论文原文', morePassages: '另外 {n} 段', precSame: '与第 1 轮相同',
  roundReply: '第 {n} 轮回复', replyForRound: '第 {n} 轮的回复', runRound: '运行第 {n} 轮', editToRun: '改一下回复再运行第 {n} 轮',
  trySample: '用作者真实回复作为第 {n} 轮', resetTo: '恢复为第 {n} 轮的回复', viewingRound: '正在看第 {n} 轮 · 编辑框里是下一轮的回复', jumpLatest: '回到最新',
  src_demo: '为演示写的初稿，不是作者原文', src_authors: '作者在 OpenReview 上的真实回复',
  demoDraftNote: '这份初稿是为演示写的，不是作者原文；作者的真实回复可作为第 2 轮。',
  examplesNote: '样例是 ICLR 2023 的真实审稿意见和投稿版 PDF，检索时排除同一篇论文。',
  anc_table: '{n} 张表', sh_resolved: '已回应', sh_partial: '部分', sh_unresolved: '未回应', flipTip: '与上一轮相比的变化', anc_figure: '{n} 张图', anc_section: '{n} 个小节', memTitle: '审稿人记得第 {n} 轮', memJump: '看审稿人', paperAt: '论文第 {n} 页', quoteMore: '展开全部',
  vw_fully_resolved: "主要意见看起来都已回应。", vw_partially_resolved: "还有一些重要意见看起来没回应好。", vw_partially_resolved_or_unresolved: "主要意见看起来还没解决。", vw_none: "没有结论。", whyOpen: "覆盖与引用核验显示 {n} 条意见中仍有 {o} 条未完全回应。", pk_section: "第 {x} 节", pk_table: "表 {x}", pk_figure: "图 {x}", pk_equation: "式 {x}", pk_theorem: "定理 {x}", pk_algorithm: "算法 {x}", err_notPdf: "这个文件不是 PDF，请上传论文的 PDF 文件。", err_damaged: "这个 PDF 不完整或已损坏，请重新导出后再试。", err_unreadable: "读不了这个 PDF，请重新导出后再试。", err_encrypted: "这个 PDF 有密码保护，请上传没有加密的版本。", err_noPages: "这个 PDF 没有页面。", err_tooManyPages: "这个 PDF 有 {n} 页，上限是 {m} 页，请去掉较长的补充材料后再上传。", err_busy: "服务器正在解析其他论文，请一分钟后再试。", err_slow: "解析这个 PDF 用时太长，请换一个小一些的文件。", err_empty: "上传的文件是空的。", err_tooBig: "这个 PDF 超过了 {n} MB。", err_cut: "上传中断了，请重试。", err_rate: "短时间内上传次数太多，请过几分钟再试。", err_noText: "这个 PDF 里读不到文字，不支持没有文字层的扫描件。", err_key: "端点拒绝了这个密钥（{c}），请检查 API 密钥。", err_404: "端点返回 404，请检查接口地址（通常以 /v1 结尾）和模型名。", err_400: "端点拒绝了请求（400）：{x}", err_429: "端点限流了（429），请稍后再试。", err_reach: "连不上端点，请检查接口地址以及服务器是否在运行。", "ex:Vision Transformer positional encoding": "视觉 Transformer 的位置编码", "ex:Adversarial training, small data": "小数据下的对抗训练", "ex:Data poisoning defense": "数据投毒防御", "Simulated Reviewer": "模拟审稿人", "Author Advocate": "作者辩护方", "Area Chair": "领域主席", Judge: "评判", "Outcome judge": "结果评判", "Single reader": "单人审读", "Reviewer (AgentReview)": "审稿人（AgentReview）", ct_weak_or_unfair_baselines: "基线偏弱", ct_missing_baselines: "缺少基线", ct_small_or_insignificant_gain: "提升不明显", ct_missing_ablation: "缺少消融", ct_insufficient_experiments_or_scale: "实验不足", ct_limited_benchmarks_or_generalization: "泛化性", ct_novelty_incremental: "新颖性", ct_theory_rigor_or_strong_assumptions: "理论", ct_narrow_scope_or_applicability: "适用范围窄", ct_efficiency_or_cost: "效率", ct_reproducibility_or_missing_details: "可复现性", ct_evaluation_protocol_or_metric: "评测方式", ct_data_contamination_or_leakage: "数据污染", ct_statistical_significance_or_variance: "显著性", ct_llm_judge_or_human_eval_reliability: "评判可靠性", ct_missing_related_work: "相关工作", ct_clarity_or_writing: "清晰度", ct_unclear_motivation: "动机", ct_limitations_or_ethics: "局限性", ct_other: "其他",
  ppDelta: "{d} 百分点", chatHistory: "对话记录",
}
const ja: Dict = {
  greeting: '査読者は何と言っていますか？',
  phReview: '査読コメントを貼り付け',
  revisedDraft: '修正した返信案', reviewLabel: '査読コメント', send: '送信', stop: '停止', newChat: '新しいチャット',
  today: '今日', prev7: '過去 7 日間', older: 'それ以前',
  openSide: 'サイドバーを開く', closeSide: 'サイドバーを閉じる', delChat: 'チャットを削除', delConfirm: 'このチャットを削除しますか？', delYes: '削除', cancel: 'キャンセル', settings: '設定',
  searchChats: 'チャットを検索', noChats: '一致するチャットはありません。', rename: '名前を変更', delSure: '削除を確定', chatMenu: 'チャットの操作',
  stopped: '停止しました。', failed: 'エラーが発生しました：{e}', retry: '再試行',
  diag: "網羅性と引用の検証", band_low: '動かしにくい', band_mid: '平均的', band_high: '変わる余地あり', st_resolved: '対応済み', st_partial: '一部対応', st_unresolved: '未対応', f_vague_promise: '約束のみ', f_points_to_section: '節を示すだけ', f_no_numbers: '数値なし', f_defensive: '防御的', f_no_new_baseline: '求められた実験がない', dQuote: '返信案で答えている箇所', dNoQuote: 'この指摘に答える箇所は返信案にありません。', dFailed: "今回は網羅性と引用の検証を計算できませんでした。",
  noGaps: 'この返信案に抜けは見つかりませんでした。',
  stRaised: 'スコア上昇', stKept: 'スコア据え置き', stLowered: 'スコア低下', viewReview: '査読コメント全文を読む', hideReview: '全文を閉じる', viewThread: '著者の返信と議論を全文で読む', hideThread: '議論を閉じる', loadFail: '原文を今は読み込めません。', noThread: 'この査読への返信は記録されていません。', finalRating: '最終的な評価', who_authors: '著者', who_reviewer: "模擬査読者", who_ac: 'エリアチェア', who_other: 'その他', allN: 'すべて（{n}）', showMore2: 'さらに {n} 件表示', precedents: '先例', showMore: 'さらに {n} 件表示', showFewer: "表示を減らす",
  moves: '返し方', openreview: 'OpenReview',
  holds: "スコア維持", softens: "スコア引き上げ", na: 'なし', more: '続き', less: '閉じる',
  skeptic: '厳密さ担当の査読者', pragmatist: '応答性担当の査読者', bigpicture: '貢献担当の査読者',
  searchModels: 'モデルを検索', searchN: "{n} 件のモデルを検索", noModel: '一致するモデルはありません。', notRunning: '停止中', recent: '最近', starred: 'お気に入り',
  star: 'お気に入りに追加', unstar: 'お気に入りから外す', moreN: 'ほか {n} 件。入力して絞り込んでください。', useAsId: '「{m}」をモデル ID として使う',
  connect: 'エンドポイントに接続', changeEp: 'エンドポイントを変更', chooseModel: 'モデルを選択', model: 'モデル',
  epTitle: 'エンドポイントに接続', epDesc: 'OpenAI 互換のサーバーなら何でも使えます。モデル一覧が検索に入ります。', back: '戻る',
  baseUrl: 'ベース URL', apiKey: 'API キー', apiKeyPh: 'ローカルサーバーなら空欄で構いません', remember: 'このブラウザにキーを保存する', show: '表示', hide: '隠す',
  fetchModels: 'モデル一覧を取得', fetching: '取得中…', typeId: 'モデル ID を直接入力する', needUrl: '先にベース URL を入力してください。',
  noList: 'このエンドポイントはモデル一覧を返しませんでした。検索欄にモデル ID を入力してください。', unreachable: 'エンドポイントに接続できません：{e}', found: "{n} 件のモデルが見つかりました。",
  stSettings: '設定', general: '一般', appearance: '表示', chat: 'チャット', data: 'データ', shortcuts: 'ショートカット', about: 'このアプリについて',
  language: '言語',
  theme: 'テーマ', themeSystem: 'システムに合わせる', themeLight: 'ライト', themeDark: 'ダーク',
  fontSize: '文字サイズ', sizeS: '小', sizeM: '中', sizeL: '大', width: '本文の幅', wNarrow: '狭い', wNormal: '標準', wWide: '広い',
  sendKey: '送信キー', sendEnter: 'Enter（Shift+Enter で改行）', sendMod: 'Ctrl/Cmd+Enter（Enter で改行）',
  showPanel: "結果予測を表示",
  precOpen: '最初に表示する先例の数', exportAll: 'すべてのチャットを書き出す', exportMd: 'Markdown で書き出す',
  clearChats: 'すべてのチャットを削除', clearKey: '保存した API キーを削除', done2: '閉じる',
  sc_send: '送信', sc_nl: '改行', sc_new: '新しいチャット', sc_side: 'サイドバーの切り替え', sc_model: 'モデルを選択', sc_concern: '指摘へ移動（1–9）', sc_close: 'パネルを閉じる',
  aboutText: 'Rebuttal Dojo は研究用のシステムデモです。採択論文の著者が似た指摘にどう答えたかを探し、返信案の抜けを指摘します。返信文そのものは書きません。',
  editRerun: '編集して再実行', addKey: 'API キーを追加', keyHint: 'このエンドポイントでモデルを動かすには API キーが必要です。モデル一覧は誰でも見られますが、実行はできません。', keyWarn: 'モデル一覧を読み込みました。ここでモデルを動かすには API キーが必要です。', version: 'バージョン', copied: 'コピーしました', copy: 'コピー', exportChat: 'チャットを書き出す', scrollDown: '最新へ',
  yesterday: '昨日', phFollow: '返信を修正する', draftPh: '返信案を貼り付け', draftReply: 'あなたの返信案', panel: '模擬査読者', hold: "{m} 人中 {h} 人がスコア維持", stillHold: "{h}/{m} 人がスコア維持", dRate: "スコア上昇率 {p}%", dCoverMain: '{n} 件中 {r} 件に対応', dHasSubst: '中身のある返信', dNoSubst: 'お礼だけの返信と変わらない', vs_better: '前の返信案より強い', vs_even: '前の返信案とほぼ同じ', vs_worse: '前の返信案より弱い', refN: '先例 {n}', stUnknown: 'スコアの記録なし', viewSource: '原文', hideSource: '閉じる', showScore: "網羅性と引用の検証を表示", showScoreD: '', showPanelD: '', exportD: '', clearKeyD: '', clearChatsD: '元に戻せません。', s1: '査読コメントを読んでいます', s2: '先例を探しています', s3: "結果を予測しています", s4: '返信案を確認しています',
  keyTitle: 'OpenRouter の API キー', keyText: "料金はあなた自身のキーに請求されます。キーはこのブラウザ内にとどまり、実行のリクエストと一緒にだけ送られます。", keySave: '保存', keyGet: 'OpenRouter でキーを取得',
  metaReview: 'エリアチェア',
  badgeAnswered: '対応済み', badgePartly: '一部対応', badgeNot: '未対応', paperPassages: '論文の該当箇所（{n}）', pageN: '{n} ページ',
  paperPdf: '論文 PDF（必須）', paperHint: '論文の PDF を追加して始めましょう', parsing: '論文を解析しています…', parsedMineru: 'MinerU で全体を解析済み', parsedPypdf: 'テキストのみ解析：表と図は読み取っていません', msCounts: '{n} 段落', msFail: 'PDF を解析できませんでした：{e}', msRemove: 'PDF を変更', needReview: '査読コメント', needDraft: '返信案', needPaper: '論文 PDF', missing: 'まだ必要なもの：{x}', msUsed: '論文', acProb: "スコア上昇確率 {p}%", acDelta: "R{n} 比 {d} pt",
  res_fully_resolved: '解決済み', res_partially_resolved: '一部解決', res_partially_resolved_or_unresolved: '一部解決または未解決',
  draftN: '第 {n} 稿',
  rounds: "修正ラウンド", roundsSub: '修正するたびに根拠チェックと判定をやり直します。判定役はそれまでのラウンドも読みます。', verdict: "結果予測", judgeMode: '予測手法', judgeModeSub: "返信の準備ができているかをどの方式で判定するか。おすすめ順です。", judgeBy: "結果予測", modeDefault: '既定', memTitle1: "予測はラウンド {n} を参照しています", memJump1: "結果予測を見る", showCrew: '委員会を表示（{n} 人）', crewOne: '査読者：{s}', expand: 'すべて表示', tag_Rehearsal: 'リハーサル', pdfOnly: 'アップロードできるのは PDF だけです。論文を PDF で書き出してください。', pdfTooBig: 'この PDF は 20 MB を超えています。', sevHead_major: '主要な指摘・{n} 件中 {r} 件に対応', sevHead_minor: '軽微な指摘・{n} 件中 {r} 件に対応', sevHead_other: 'その他の指摘', sevMinor: '軽微', roundN: 'ラウンド {n}', roundShort: 'R{n}', latest: '最新', roundFailed: '失敗',
  answeredOf: '{n} 件中 {r} 件に対応', raisePct: "上昇 {p}%", raiseTip: "スコア上昇確率：議論のあとでこの査読者がスコアを上げる見込みの推定です。採択される確率ではありません。",
  ptrMissingShort: '論文にない箇所を引用しています', ptrMissing: '{x} は論文にありません', ptrUnknown: '{x}：テキストのみの解析では確認できません', ptrFound: '{x} を確認済み',
  ptrMissingTip: '返信はここを示していますが、投稿された論文にこの箇所はありません。', ptrUnknownTip: 'テキストのみの解析では表と図を読まないため、この箇所は確認できません。', ptrFoundTip: '投稿された論文にこの箇所があります。',
  replyCites: '返信が引用している箇所', textOnlyNote: 'テキストのみの解析：表と図は読み取らないため、それらへの参照は確認しません。組み込みの例は MinerU で全体を解析しています。',
  tracking: '同じ {n} 件の指摘をラウンドをまたいで追跡', inYourPaper: 'あなたの論文では', morePassages: 'ほか {n} 箇所', precSame: 'ラウンド 1 と同じ',
  roundReply: 'ラウンド {n} の返信', replyForRound: 'ラウンド {n} の返信', runRound: 'ラウンド {n} を実行', editToRun: '返信を編集するとラウンド {n} を実行できます',
  trySample: '著者の実際の返信をラウンド {n} として試す', resetTo: 'ラウンド {n} の返信に戻す', viewingRound: 'ラウンド {n} を表示中・編集欄には次の返信があります', jumpLatest: '最新へ移動',
  src_demo: 'このデモ用に書いた最初の返信案で、著者の文章ではありません', src_authors: 'OpenReview にある著者の実際の返信',
  demoDraftNote: 'この最初の返信案はデモ用に書いたもので、著者の文章ではありません。著者の実際の返信はラウンド 2 で試せます。',
  examplesNote: '例は ICLR 2023 の実際の査読と投稿版 PDF です。同じ論文の先例は除いています。',
  anc_table: '表 {n} 個', anc_table1: '表 {n} 個', anc_figure1: '図 {n} 個', anc_section1: '{n} 節', sh_resolved: '対応済み', sh_partial: '一部', sh_unresolved: '未対応', flipTip: '前のラウンドからの変化', anc_figure: '図 {n} 個', anc_section: '{n} 節', memTitle: '査読者はラウンド {n} を覚えています', memJump: '査読者を見る', paperAt: '論文・{n} ページ', viewingHint: '編集欄には次の返信があります', quoteMore: 'すべて表示',
  'ex:Missing baselines': '比較手法の不足', 'ex:Small gain and clarity': "改善幅の小ささと分かりやすさ", 'ex:Novelty challenge': '新規性への疑問',
  mdoc_outcome_judge: '論文、査読コメント、あなたの返信、Dojo の指摘ごとの網羅性と引用の検証を読み、査読者が納得するかを予測します。', mdoc_whole_paper: '論文、査読コメント、あなたの返信だけを読みます。Dojo の網羅性と引用の検証は使いません。', mdoc_calibrated_panel: '委員会の議論を見られます。一人があなたの査読者を演じ、一人があなたの側に立ち、エリアチェアが判断します。判定は厳しめです。', mdoc_agentreview: '模擬査読者が AgentReview と同じように元の査読者になりきり、あなたの返信を読んで査読とスコアを更新します。', mdoc_liang: '一人の模擬査読者があなたの返信と合わせて論文を読み直し、更新した査読を書きます。',
  vw_fully_resolved: "主要な指摘には答えられているようです。", vw_partially_resolved: "重要な指摘のいくつかがまだ残っているようです。", vw_partially_resolved_or_unresolved: "主要な指摘はまだ解決していないようです。", vw_none: "判定なし。", whyOpen: "網羅性と引用の検証では {n} 件中 {o} 件の指摘がまだ十分に対応されていません。", pk_section: "{x} 節", pk_table: "表 {x}", pk_figure: "図 {x}", pk_equation: "式 {x}", pk_theorem: "定理 {x}", pk_algorithm: "アルゴリズム {x}", err_notPdf: "このファイルは PDF ではありません。論文を PDF ファイルでアップロードしてください。", err_damaged: "この PDF は途中で切れているか壊れているようです。書き出し直してからもう一度お試しください。", err_unreadable: "この PDF を読み込めませんでした。書き出し直してからもう一度お試しください。", err_encrypted: "この PDF はパスワードで保護されています。保護のないものをアップロードしてください。", err_noPages: "この PDF にはページがありません。", err_tooManyPages: "この PDF は {n} ページあります。上限は {m} ページなので、長い補足資料を除いてアップロードしてください。", err_busy: "サーバーがほかの論文を読み込み中です。1 分ほどしてからもう一度お試しください。", err_slow: "この PDF の読み込みに時間がかかりすぎました。もっと小さいファイルでお試しください。", err_empty: "アップロードされたファイルが空です。", err_tooBig: "この PDF は {n} MB を超えています。", err_cut: "アップロードが途中で切れました。もう一度お試しください。", err_rate: "短時間にアップロードが多すぎます。数分待ってからもう一度お試しください。", err_noText: "この PDF から文字を読み取れませんでした。文字情報のないスキャン PDF には対応していません。", err_key: "エンドポイントがキーを拒否しました（{c}）。API キーを確認してください。", err_404: "エンドポイントが 404 を返しました。ベース URL（通常は /v1 で終わります）とモデル名を確認してください。", err_400: "エンドポイントがリクエストを拒否しました（400）：{x}", err_429: "エンドポイントが回数制限中です（429）。少し待ってからもう一度お試しください。", err_reach: "エンドポイントに接続できません。ベース URL とサーバーが動いているかを確認してください。", "ex:Vision Transformer positional encoding": "Vision Transformer の位置符号化", "ex:Adversarial training, small data": "少量データでの敵対的学習", "ex:Data poisoning defense": "データポイズニング対策", "Simulated Reviewer": "模擬査読者", "Author Advocate": "著者側の代弁者", "Area Chair": "エリアチェア", Judge: "判定役", "Outcome judge": "結果の判定役", "Single reader": "単独の読み手", "Reviewer (AgentReview)": "査読者（AgentReview）", ct_weak_or_unfair_baselines: "比較手法が弱い", ct_missing_baselines: "比較手法の不足", ct_small_or_insignificant_gain: "改善幅が小さい", ct_missing_ablation: "アブレーション不足", ct_insufficient_experiments_or_scale: "実験が限定的", ct_limited_benchmarks_or_generalization: "汎化性", ct_novelty_incremental: "新規性", ct_theory_rigor_or_strong_assumptions: "理論", ct_narrow_scope_or_applicability: "適用範囲が狭い", ct_efficiency_or_cost: "効率", ct_reproducibility_or_missing_details: "再現性", ct_evaluation_protocol_or_metric: "評価方法", ct_data_contamination_or_leakage: "データ汚染", ct_statistical_significance_or_variance: "有意性", ct_llm_judge_or_human_eval_reliability: "評価者の信頼性", ct_missing_related_work: "関連研究", ct_clarity_or_writing: "分かりやすさ", ct_unclear_motivation: "動機", ct_limitations_or_ethics: "限界", ct_other: "その他",
  ppDelta: '{d} pt', chatHistory: 'チャット履歴',
}

const D: Record<Lang, Dict> = { en, zh, ja }

export const tr = (lang: Lang, k: string, p?: Record<string, string | number>) => {
  const s = (D[lang][k] ?? en[k] ?? k).replace(/\{(\w+)\}/g, (_, n) => String(p?.[n] ?? ''))
  return s
}
// The language being shown, for helpers outside React (concern names, pointer names).
export let NOW: Lang = 'en'
export const setNow = (l: Lang) => { NOW = l }
// Server texts arrive in English; these show them in the chosen language.
const ERRS: [RegExp, string, ((m: RegExpMatchArray) => Record<string, string>)?][] = [
  [/This file is not a PDF/, 'err_notPdf'], [/truncated or damaged/, 'err_damaged'], [/could not be read\. Export/, 'err_unreadable'], [/password-protected/, 'err_encrypted'],
  [/has no pages/, 'err_noPages'], [/has (\d+) pages\. The limit is (\d+)/, 'err_tooManyPages', m => ({ n: m[1], m: m[2] })], [/server is busy/, 'err_busy'], [/took too long/, 'err_slow'],
  [/upload was empty/, 'err_empty'], [/larger than (\d+) MB/, 'err_tooBig', m => ({ n: m[1] })], [/upload was cut off/, 'err_cut'], [/Only PDF files can be uploaded/, 'pdfOnly'],
  [/Too many uploads/, 'err_rate'], [/No text could be read/, 'err_noText'], [/rejected the key \((\d+)\)/, 'err_key', m => ({ c: m[1] })], [/answered 404/, 'err_404'],
  [/rejected the request \(400\):\s*(.*)/, 'err_400', m => ({ x: m[1] })], [/rate limiting \(429\)/, 'err_429'], [/Cannot reach the endpoint/, 'err_reach'],
]
export const locMsg = (lang: Lang, msg: string) => { if (lang === 'en' || !msg) return msg; for (const [re, k, f] of ERRS) { const m = msg.match(re); if (m) return tr(lang, k, f ? f(m) : undefined) } return msg }
export const locVerdict = (lang: Lang, v: string) => {
  if (lang === 'en' || !v) return v
  let out = v
  for (const r of ['partially_resolved_or_unresolved', 'partially_resolved', 'fully_resolved', 'none']) { const e = en['vw_' + r]; if (out.startsWith(e)) { out = tr(lang, 'vw_' + r) + out.slice(e.length); break } }
  return out.replace(/Coverage and citation verification still finds (\d+) of (\d+) concerns not fully addressed\./, (_, o, n) => tr(lang, 'whyOpen', { o, n })).replace(/([。！？])\s+/g, '$1')
}
export const ptrLoc = (p: any) => tr(NOW, 'pk_' + p.kind, { x: p.label })
export type TFn = (k: string, p?: Record<string, string | number>) => string
export const Ctx = createContext<{ t: TFn; s: Settings; set: (p: Partial<Settings>) => void }>({ t: (k) => k, s: DEFAULTS, set: () => {} })
export const useI = () => useContext(Ctx)
