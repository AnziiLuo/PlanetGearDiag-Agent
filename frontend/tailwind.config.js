/** @type {import('tailwindcss').Config} */
// 设计 token 定稿见《前端修改建议.md》§四 (经 frontend_demo.html 迭代确认):
// 纯白纸面 + 金线框; 三栏平涂分区 (左暖米/中白/右冷绿); 冷调仪器面板;
// 橙 agent 色只给"正在行动"; 语义/分类色降饱和蒙纸灰。
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: {
          DEFAULT: "#FFFFFF",
          deep: "#F4F1E9",
          soft: "#FFFFFF",
        },
        well: {
          warm: "#F7F4ED", // 左栏凹槽: 输入/配置
          cool: "#F2F5F2", // 右栏凹槽: 分析/观测
        },
        instrument: {
          DEFAULT: "#EDF1F6", // 仪器面板底 (冷蓝灰)
          border: "#C5CFDA",
          line: "#D5DDE6",
          plot: "#FAFCFE", // 绘图区
          grid: "#DCE3EB",
          floor: "#B8C2CE",
        },
        ink: {
          DEFAULT: "#1B2845",
          700: "#2A3658",
          600: "#4A5878",
          400: "#8A93A8",
          300: "#B6BCCB",
        },
        flag: {
          DEFAULT: "#1F5054",
          soft: "#D6DEDA",
        },
        signal: {
          amber: "#B8860B",
        },
        rule: {
          DEFAULT: "#D9CFB8",
          strong: "#B5A985",
        },
        // agent 行动色: 全站唯一高能量色, 只用于"正在发生"的指示
        agent: {
          DEFAULT: "#D9531E",
        },
        // 语义状态 (降饱和)
        ok: { DEFAULT: "#3E6B4F" },
        warn: { DEFAULT: "#B8860B" },
        danger: { DEFAULT: "#A63A2B" },
        // 假设/证据分类色板 (蒙纸灰, 供条形榜/图表)
        cat: {
          planet: "#A63A2B",
          sun: "#B8860B",
          ring: "#1F5054",
          geo: "#5B4A6B",
          bearing: "#3E6B4F",
          carrier: "#4A5878",
          other: "#8A93A8",
        },
      },
      fontFamily: {
        display: ['"Fraunces"', '"Noto Serif SC"', "Georgia", '"SimSun"', "serif"],
        body: ['"Inter Tight"', '"MiSans"', '"Noto Sans SC"', '"Microsoft YaHei"', "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono"', "ui-monospace", "Menlo", "Consolas", "monospace"],
      },
      letterSpacing: {
        caps: "0.14em",
        entry: "0.08em",
      },
      boxShadow: {
        leaf: "0 1px 0 #D9CFB8, 0 12px 24px -20px rgba(27,40,69,0.18)",
        card: "0 1px 0 #D9CFB8, 0 2px 6px -3px rgba(27,40,69,0.08)",
        pressed: "inset 0 0 0 1px #B5A985",
      },
      backgroundImage: {
        "paper-grain":
          "radial-gradient(circle at 20% 20%, rgba(27,40,69,0.02) 0, transparent 40%), radial-gradient(circle at 80% 70%, rgba(217,83,30,0.015) 0, transparent 45%)",
      },
      transitionDuration: {
        fast: "150ms",
        slow: "300ms",
      },
    },
  },
  plugins: [],
};
