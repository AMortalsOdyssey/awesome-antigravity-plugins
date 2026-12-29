// A local nearest-neighbour classifier trained on the two catalog translations.
// Query and listing tokens share concept names across Chinese and English.
const concepts = [
  ["macos", /mac(?:os)?\b|苹果电脑|菜单栏|menu bar/gi],
  ["menubar", /菜单栏|menu bar|status bar|状态栏/gi],
  ["windows", /windows?\b|win(?:10|11)?\b|任务栏/gi],
  ["quota", /quota[s]?|allowance|remaining|limits?\b|用量|限额|额度|配额|余量|还剩|剩余|用完/gi],
  ["hud", /\bhud\b|floating|overlay|悬浮|浮窗|常驻/gi],
  ["reset", /countdown|resets?|倒计时|恢复时间|重置/gi],
  ["appearance", /themes?|colors?|palette|主题|配色|皮肤|美化|换肤/gi],
  ["dark", /dark|night mode|黑色|夜间|深色|暗色/gi],
  ["chinese", /zh-cn|chinese|中文|汉化/gi],
  ["memory", /memories|memory|remember|记住|记忆|跨会话/gi],
  ["chat", /chats?|conversations?|sessions?|聊天|会话|对话/gi],
  ["history", /history|past|previous|找回|之前|历史|记录/gi],
  ["remote", /remote|远程|手机控制|远控/gi],
  ["voice", /voice|speech|dictation|语音|朗读|听写/gi],
  ["dictation", /voice input|speech.to.text|transcri|dictat|语音输入|听写|转写|麦克风/gi],
  ["retrieve", /retriev|find past|search history|prompt search|找回|检索|查找|搜索历史/gi],
  ["bookmark", /bookmarks?|收藏|书签|标记/gi],
  ["local", /offline|local.only|本地|离线|隐私|不联网/gi],
  ["notify", /notifications?|alerts?|notify|提醒|通知|告警/gi],
  ["account", /accounts?|登录|切号|账号|帐号/gi],
  ["switch", /switch|切换/gi],
  ["project", /workspaces?|projects?|项目|工作区/gi],
  ["pin", /pinned|pin\b|固定|置顶/gi],
  ["image", /images?|pictures?|图片|绘图|生成图/gi],
  ["font", /fonts?|字体/gi],
];
const stopWords = new Set("the and to in for with from by as an is or it can want use my me show on of how that without find see need help plugin plugins antigravity agy github com https".split(" "));

function tokenize(text) {
  const words = new Set();
  const lower = text.toLowerCase();
  for (const [concept, pattern] of concepts) {
    if (lower.search(pattern) >= 0) words.add("@" + concept);
  }
  for (const token of lower.match(/[a-z][a-z0-9]{1,}|[\u3400-\u9fff]+/g) || []) {
    if (stopWords.has(token)) continue;
    if (/^[a-z]/.test(token)) words.add(token);
    else for (let i = 1; i < token.length; i++) words.add(token.slice(i - 1, i + 1));
  }
  return words;
}

function trainSearch(cards) {
  const documents = cards.map(card => {
    const summary = [".details", ".description", ".tags"].map(selector => card.querySelector(selector).textContent).join(" ");
    return {card, words: tokenize(card.dataset.search), summary: tokenize(summary)};
  });
  const frequency = new Map();
  for (const {words} of documents) {
    for (const word of words) frequency.set(word, (frequency.get(word) || 0) + 1);
  }
  return query => {
    const terms = [...tokenize(query)].filter(word => frequency.has(word));
    const votes = new Map();
    const scores = documents.map(({card, words, summary}) => {
      let shared = 0;
      let conceptsMatched = 0;
      for (const word of terms) {
        if (!words.has(word)) continue;
        const weight = 1 + Math.log(cards.length / frequency.get(word));
        if (word.startsWith("@") && summary.has(word)) conceptsMatched++;
        shared += weight * (word.startsWith("@") ? 2.5 : 1) * (summary.has(word) ? 1.65 : 1);
      }
      return {card, score: shared * (1 + conceptsMatched) / Math.sqrt(words.size + 20)};
    }).filter(row => row.score > 0).sort((a, b) => b.score - a.score);
    // Weighted k-NN votes let related tasks reinforce each other.
    for (const {card, score} of scores.slice(0, 7)) {
      const group = card.dataset.group;
      votes.set(group, (votes.get(group) || 0) + score);
    }
    const output = new Map();
    for (const {card, score} of scores) {
      if (score < scores[0].score * 0.33) break;
      output.set(card, score + (votes.get(card.dataset.group) || 0) * 0.07);
    }
    return output;
  };
}
