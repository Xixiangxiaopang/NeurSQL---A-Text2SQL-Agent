# NeurSQL 🚀

> Talk to your database like you talk to a friend. No SQL expertise required.

## What is this? 🤔

NeurSQL is a **local-first** AI-powered SQL assistant that turns your natural language questions into database queries. Just ask "show me last month's sales" and boom - you get the data. No more wrestling with JOINs and subqueries!

Built with ❤️ for data analysts, product managers, and anyone who needs data but doesn't want to write SQL.

## ✨ Features

| Feature | Description |
|---------|-------------|
| 🗣️ **Natural Language Queries** | Ask questions in plain Chinese/English, get SQL results |
| 🧠 **RAG-Enhanced** | Powered by LightRAG for smarter schema understanding |
| 🔄 **Auto SQL Fixing** | Made a typo? The system auto-corrects common SQL errors |
| 💬 **Multi-turn Conversations** | Ask follow-up questions, the context is remembered |
| 🗄️ **Multi-Database Support** | MySQL, PostgreSQL, SQLite - pick your flavor |
| ⚡ **Streaming Responses** | See results in real-time via SSE |
| 🏠 **Local-First** | Your data stays on your machine. Privacy first! |

## 🏗️ Project Structure

```
NeurSQL/
├── NeurSQL/
│   ├── api/                 # FastAPI server & endpoints
│   ├── cli/                 # Command-line interface
│   ├── config/              # Configuration management
│   └── core/                # The brain 🧠
│       ├── agent/           # ReAct Agent (reasoning loop)
│       ├── skills/          # Skill-based task routing
│       ├── sql_fixer/       # Auto SQL correction
│       ├── rag/             # LightRAG integration
│       ├── planner/         # Multi-step query planning
│       ├── session/         # Conversation memory
│       └── schema_linker/   # Question-to-schema matching
├── frontend/                # Web UI (vanilla JS + SSE)
├── tests/                   # Test suites
└── docs/                    # Documentation
```

## 🚀 Quick Start

### Installation

```bash
pip install -e ".[api,web]"
```

### Setup

```bash
# Interactive configuration wizard
NeurSQL config

# Or manually create ~/.NeurSQL/config.yaml
```

### Run It

```bash
# Start API server
NeurSQL api

# Start Web UI
NeurSQL web

# Or just ask from CLI
NeurSQL "查询上个月销售额最高的门店"
```

## 🎯 How It Works

```
User Question
     │
     ▼
┌─────────────┐
│ Intent      │  What do you want?
│ Classification
└──────┬──────┘
       │
       ▼
┌─────────────┐
│ Schema      │  Find relevant tables
│ Linking     │
└──────┬──────┘
       │
       ▼
┌─────────────┐
│ RAG         │  Enhance with context
│ Retrieval   │
└──────┬──────┘
       │
       ▼
┌─────────────┐
│ SQL         │  Generate & execute
│ Generation  │
└──────┬──────┘
       │
       ▼
   Results! 🎉
```

## 📚 Documentation

- [Architecture Guide](docs/dev/ARCHITECTURE.md) - Deep dive into the system
- [Knowledge Checklist](docs/dev/KNOWLEDGE_CHECKLIST.md) - Interview prep & concepts
- [Deployment Guide](docs/DEPLOYMENT.md) - Production deployment

## 🤝 Contributing

Pull requests are welcome! For major changes, please open an issue first.

## 📄 License

MIT License - use it however you want!

---

<br>
<br>

---

# NeurSQL 🚀

> 像和朋友聊天一样查询数据库，不需要懂 SQL。

## 这是个啥？🤔

NeurSQL 是一个**本地优先**的 AI 数据查询助手，把你的自然语言问题自动转成数据库查询。直接问"上个月销售额多少"，立马给你结果。再也不用和 JOIN、子查询死磕了！

专为数据分析师、产品经理和所有需要数据但不想写 SQL 的小伙伴打造 ❤️

## ✨ 功能亮点

| 功能 | 说明 |
|------|------|
| 🗣️ **自然语言查询** | 用中文/英文提问，直接出结果 |
| 🧠 **RAG 增强** | LightRAG 加持，更懂你的数据库结构 |
| 🔄 **SQL 自动修正** | 写错字段名？系统自动帮你改 |
| 💬 **多轮对话** | 追问、改条件，上下文都记着 |
| 🗄️ **多数据库支持** | MySQL、PostgreSQL、SQLite 随你选 |
| ⚡ **流式响应** | SSE 实时输出，不用干等 |
| 🏠 **本地优先** | 数据不出本机，隐私有保障 |

## 🏗️ 项目结构

```
NeurSQL/
├── NeurSQL/
│   ├── api/                 # FastAPI 服务端
│   ├── cli/                 # 命令行工具
│   ├── config/              # 配置管理
│   └── core/                # 核心逻辑 🧠
│       ├── agent/           # ReAct 智能体（推理循环）
│       ├── skills/          # Skill 任务路由
│       ├── sql_fixer/       # SQL 自动修正
│       ├── rag/             # LightRAG 集成
│       ├── planner/         # 多步查询规划
│       ├── session/         # 会话记忆
│       └── schema_linker/   # 问题-Schema 匹配
├── frontend/                # Web 界面（原生 JS + SSE）
├── tests/                   # 测试用例
└── docs/                    # 文档
```

## 🚀 快速开始

### 安装

```bash
pip install -e ".[api,web]"
```

### 配置

```bash
# 交互式配置向导
NeurSQL config

# 或手动创建 ~/.NeurSQL/config.yaml
```

### 启动

```bash
# 启动 API 服务
NeurSQL api

# 启动 Web 界面
NeurSQL web

# 或者直接命令行查询
NeurSQL "查询上个月销售额最高的门店"
```

## 🎯 工作原理

```
用户问题
   │
   ▼
┌─────────────┐
│ 意图分类    │  你想干啥？
└──────┬──────┘
       │
       ▼
┌─────────────┐
│ Schema      │  找到相关的表
│ 匹配        │
└──────┬──────┘
       │
       ▼
┌─────────────┐
│ RAG 检索    │  增加上下文
└──────┬──────┘
       │
       ▼
┌─────────────┐
│ SQL 生成    │  生成并执行
└──────┬──────┘
       │
       ▼
   出结果啦！🎉
```


## 🤝 参与贡献

欢迎 PR！大改动请先开 issue 讨论。

## 📄 开源协议

MIT License - 随便用
