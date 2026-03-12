# Douyin Monitor - 抖音博主爆款监控系统

抖音博主作品监控工具，自动追踪博主新作品，智能检测爆款内容，提取视频文案，下载视频素材。

## 功能特性

- **博主管理**: 添加、分组、批量导入抖音博主
- **作品监控**: 定时抓取博主新作品，追踪数据变化
- **爆款检测**: 四维评分算法，自动识别爆款潜力内容
- **文案提取**: 优先抓取抖音原生字幕，Whisper ASR 兜底
- **视频下载**: 去水印下载，批量操作，进度追踪
- **数据分析**: 仪表盘、趋势图、博主排行、爆款排行

## 快速开始

### Docker 部署 (推荐)

```bash
# 1. 复制环境变量
cp .env.example .env

# 2. 编辑 .env，填入抖音 Cookie
nano .env

# 3. 启动
docker-compose up -d

# 4. 访问
# 前端: http://localhost:3000
# API:  http://localhost:8000/docs
```

### 本地开发

```bash
# 后端
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# 前端
cd frontend
npm install
npm run dev
```

## 技术栈

- **后端**: Python 3.11 + FastAPI + SQLAlchemy + APScheduler
- **前端**: React 18 + TypeScript + Tailwind CSS + shadcn/ui + Recharts
- **部署**: Docker Compose
