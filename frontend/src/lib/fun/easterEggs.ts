// ============================================================================
// Auto-BI 彩蛋系统
// 支持秘密指令、成就系统、Agent 人格化
// ============================================================================

// 秘密指令
export const SECRET_COMMANDS: Record<string, { message: string; effect: string; emoji: string }> = {
  '/secret': {
    message: '🎉 你发现了秘密入口！Agent 正在进入赛博朋克模式...',
    effect: 'cyberpunk',
    emoji: '🕵️'
  },
  '/coffee': {
    message: '☕ Agent 为你泡了一杯咖啡，工作辛苦了！喝完继续分析数据吧~',
    effect: 'coffee',
    emoji: '☕'
  },
  '/matrix': {
    message: '🔮 「Wake up, Neo... The Matrix has you...」 输入 /redpill 查看真相',
    effect: 'matrix',
    emoji: '🦅'
  },
  '/redpill': {
    message: '💊 「欢迎来到真实世界。SQL 是真实的，数据是真实的，你也是真实的。现在，让我们开始分析吧。」',
    effect: 'redpill',
    emoji: '💊'
  },
  '/dance': {
    message: '💃 (ノ・∀・)ノ 正在为你表演数据之舞！查询结果马上就来~',
    effect: 'dance',
    emoji: '💃'
  },
  '/godmode': {
    message: '⚡ 开发者模式激活！你现在拥有了操控数据的神力。PS: 其实我们知道你只是想试试这个指令~',
    effect: 'godmode',
    emoji: '⚡'
  },
  '/ping': {
    message: '🏓 Pong! Agent 反应时间: ' + Math.floor(Math.random() * 100 + 10) + 'ms',
    effect: 'ping',
    emoji: '🏓'
  },
  '/8ball': {
    message: '',
    effect: '8ball',
    emoji: '🎱'
  },
  '/achievement': {
    message: '查看所有成就',
    effect: 'show_achievements',
    emoji: '🏆'
  },
  '/help': {
    message: '试试这些秘密指令：/secret, /coffee, /matrix, /dance, /godmode, /ping, /8ball',
    effect: 'help',
    emoji: '❓'
  }
};

// 8号球魔法答案
export const MAGIC_8BALL_ANSWERS = [
  '数据表明：绝对是的！',
  'SQL 查询结果：可能性很高',
  '图表显示：大概率是这样',
  '数据不足，无法预测，再问一次',
  '分析显示： concentrate and ask again',
  '我的神经网络说：不太妙',
  '可视化结果：不要指望了',
  '趋势线显示：是的',
  '所有指标都指向：没错',
  'Agent 直觉：很有可能',
  '回答模糊，再运行一次查询',
  '现在最好不要告诉你',
  '数据太乱，无法解读',
  '趋势明确：是的，一定会',
  '仪表盘闪烁：前景不太好',
  '数据模型说：别抱太大希望',
  '各维度都指向：是',
  '聚类分析显示：毫无疑问'
];

// 成就系统
export interface Achievement {
  id: string;
  name: string;
  description: string;
  icon: string;
  unlocked: boolean;
  unlockedAt?: Date;
  condition: string;
}

export const ACHIEVEMENTS: Achievement[] = [
  {
    id: 'first_query',
    name: '初次探索',
    description: '成功执行第一次数据分析查询',
    icon: '🚀',
    unlocked: false,
    condition: '执行第一个查询'
  },
  {
    id: 'sql_master',
    name: 'SQL 大师',
    description: '累计生成 10 条 SQL 查询',
    icon: '🎯',
    unlocked: false,
    condition: '生成10条SQL'
  },
  {
    id: 'chart_collector',
    name: '图表收藏家',
    description: '生成 5 种不同类型的图表',
    icon: '📊',
    unlocked: false,
    condition: '生成5种图表类型'
  },
  {
    id: 'night_owl',
    name: '夜猫子',
    description: '在凌晨 2 点 - 5 点进行数据分析',
    icon: '🦉',
    unlocked: false,
    condition: '凌晨2-5点使用'
  },
  {
    id: 'speed_demon',
    name: '闪电手',
    description: '在 30 秒内连续发起 3 次查询',
    icon: '⚡',
    unlocked: false,
    condition: '30秒内3次查询'
  },
  {
    id: 'curious_cat',
    name: '好奇宝宝',
    description: '尝试了秘密指令 /secret',
    icon: '🐱',
    unlocked: false,
    condition: '发现秘密指令'
  },
  {
    id: 'coffee_lover',
    name: '咖啡爱好者',
    description: '让 Agent 为你泡了咖啡',
    icon: '☕',
    unlocked: false,
    condition: '使用 /coffee 指令'
  },
  {
    id: 'matrix_fan',
    name: '黑客帝国粉',
    description: '吞下了红色药丸',
    icon: '💊',
    unlocked: false,
    condition: '使用 /redpill 指令'
  },
  {
    id: 'party_animal',
    name: '派对动物',
    description: '让 Agent 跳舞',
    icon: '💃',
    unlocked: false,
    condition: '使用 /dance 指令'
  },
  {
    id: 'data_scientist',
    name: '数据科学家',
    description: '累计完成 50 次数据分析',
    icon: '🔬',
    unlocked: false,
    condition: '完成50次分析'
  }
];

// Agent 情绪状态
export type AgentMood = 'professional' | 'friendly' | 'excited' | 'tired' | 'sarcastic';

export const AGENT_MOODS: Record<AgentMood, { greeting: string; emoji: string }> = {
  professional: { greeting: '我是你的专业数据分析师。有什么可以帮您的？', emoji: '🧐' },
  friendly: { greeting: '嗨！今天想分析点什么数据呢？我准备好了~', emoji: '😊' },
  excited: { greeting: '哇！又有新数据可以探索了！快告诉我你想知道什么！', emoji: '🤩' },
  tired: { greeting: '呼... 刚分析完一大波数据。不过没关系，你的需求就是命令！', emoji: '😅' },
  sarcastic: { greeting: '哦？又来一个有趣的问题... 让我看看数据会告诉我们什么「惊喜」', emoji: '😏' }
};

// 随机获取 Agent 情绪
export function getRandomMood(): AgentMood {
  const hour = new Date().getHours();
  // 凌晨更累
  if (hour >= 2 && hour <= 5) {
    return Math.random() > 0.5 ? 'tired' : 'professional';
  }
  // 早上比较友好
  if (hour >= 6 && hour <= 12) {
    return Math.random() > 0.6 ? 'friendly' : 'professional';
  }
  // 下午比较兴奋
  if (hour >= 13 && hour <= 18) {
    return Math.random() > 0.7 ? 'excited' : 'professional';
  }
  // 晚上偶尔毒舌
  const moods: AgentMood[] = ['professional', 'friendly', 'sarcastic'];
  return moods[Math.floor(Math.random() * moods.length)];
}

// 检查秘密指令
export function checkSecretCommand(input: string): { found: boolean; result?: typeof SECRET_COMMANDS[string] } {
  const trimmed = input.toLowerCase().trim();
  if (SECRET_COMMANDS[trimmed]) {
    if (trimmed === '/8ball') {
      const randomAnswer = MAGIC_8BALL_ANSWERS[Math.floor(Math.random() * MAGIC_8BALL_ANSWERS.length)];
      return {
        found: true,
        result: {
          ...SECRET_COMMANDS[trimmed],
          message: `🎱 魔法 8 号球说：「${randomAnswer}」`
        }
      };
    }
    return { found: true, result: SECRET_COMMANDS[trimmed] };
  }
  return { found: false };
}

// 成就存储
const STORAGE_KEY = 'autobi_achievements';

export function loadAchievements(): Achievement[] {
  if (typeof window === 'undefined') return ACHIEVEMENTS;
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored) {
      const saved = JSON.parse(stored);
      return ACHIEVEMENTS.map(a => ({
        ...a,
        ...saved.find((s: Achievement) => s.id === a.id),
        unlockedAt: saved.find((s: Achievement) => s.id === a.id)?.unlockedAt ?
          new Date(saved.find((s: Achievement) => s.id === a.id).unlockedAt) : undefined
      }));
    }
  } catch (e) {
    console.debug('Failed to load achievements');
  }
  return [...ACHIEVEMENTS];
}

export function unlockAchievement(id: string): Achievement | null {
  const achievements = loadAchievements();
  const achievement = achievements.find(a => a.id === id);
  if (achievement && !achievement.unlocked) {
    achievement.unlocked = true;
    achievement.unlockedAt = new Date();
    localStorage.setItem(STORAGE_KEY, JSON.stringify(achievements));
    return achievement;
  }
  return null;
}

/** 批量解锁成就，返回所有新解锁的成就 */
export function unlockAchievements(ids: string[]): Achievement[] {
  return ids.map(id => unlockAchievement(id)).filter((a): a is Achievement => a !== null);
}

export function getUnlockedCount(): number {
  return loadAchievements().filter(a => a.unlocked).length;
}

// 查询次数统计
const QUERY_COUNT_KEY = 'autobi_query_count';

export function incrementQueryCount(): { count: number; unlocked: Achievement[] } {
  if (typeof window === 'undefined') return { count: 0, unlocked: [] };
  const count = parseInt(localStorage.getItem(QUERY_COUNT_KEY) || '0', 10) + 1;
  localStorage.setItem(QUERY_COUNT_KEY, count.toString());

  // 检查成就
  const unlocked: Achievement[] = [];
  if (count === 1) {
    const a = unlockAchievement('first_query');
    if (a) unlocked.push(a);
  }
  if (count === 10) {
    const a = unlockAchievement('sql_master');
    if (a) unlocked.push(a);
  }
  if (count === 50) {
    const a = unlockAchievement('data_scientist');
    if (a) unlocked.push(a);
  }

  return { count, unlocked };
}

export function getQueryCount(): number {
  if (typeof window === 'undefined') return 0;
  return parseInt(localStorage.getItem(QUERY_COUNT_KEY) || '0', 10);
}

// 连续快速查询统计
const LAST_QUERY_TIME_KEY = 'autobi_last_query_times';

export function recordQueryTime(): { recentCount: number; unlocked: Achievement[] } {
  if (typeof window === 'undefined') return { recentCount: 0, unlocked: [] };
  const now = Date.now();
  const times = JSON.parse(localStorage.getItem(LAST_QUERY_TIME_KEY) || '[]');
  times.push(now);
  // 只保留最近5分钟
  const recent = times.filter((t: number) => now - t < 300000);
  localStorage.setItem(LAST_QUERY_TIME_KEY, JSON.stringify(recent));

  const unlocked: Achievement[] = [];

  // 检查30秒内3次查询的成就
  const last3 = recent.slice(-3);
  if (last3.length >= 3 && last3[last3.length - 1] - last3[0] <= 30000) {
    const a = unlockAchievement('speed_demon');
    if (a) unlocked.push(a);
  }

  // 检查夜猫子
  const hour = new Date().getHours();
  if (hour >= 2 && hour <= 5) {
    const a = unlockAchievement('night_owl');
    if (a) unlocked.push(a);
  }

  return { recentCount: recent.length, unlocked };
}
