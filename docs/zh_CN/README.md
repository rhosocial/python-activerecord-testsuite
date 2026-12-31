# 测试套件文档

本文档提供了使用测试套件的全面指南。

## 目录
- [1. 简介](#1-简介)
- [2. 后端开发者入门](#2-后端开发者入门)

## [1. 简介](#1-简介)

欢迎使用 ActiveRecord 测试套件。该软件包为所有与 `rhosocial-activerecord` 库集成的数据库后端提供了一套标准化的测试合约。

其主要目标是确保每个后端（无论是官方的还是第三方的）都遵循核心库所期望的一致且正确的行为。测试套件基于以下三大支柱构建：

- **功能测试**：验证独立的、原子性的功能（例如，CRUD 操作、查询方法、字段类型）。
- **真实场景测试**：模拟复杂的业务逻辑，测试不同组件之间的交互。
- **性能基准测试**：衡量和比较不同后端之间的性能指标。

**重要**：此测试套件仅包含测试逻辑与共享夹具契约，不管理您的数据库环境。后端需为自己的测试环境提供 `backend_scenario`、目录级夹具与 schema 设置。后端建议契约记录在 `src/rhosocial/activerecord/testsuite/feature/backend/suggestion/README.md`。

### 架构概述

测试套件和后端关系遵循明确的关注点分离：

```mermaid
graph TB
    subgraph "后端包" 
        direction TB
        MYSQL[rhosocial-activerecord-mysql<br/>- 后端实现<br/>- Schema定义<br/>- 后端特定测试]
        DEFAULT[rhosocial-activerecord<br/>- 默认后端<br/>- 核心功能<br/>- 后端特定测试]
    end

    subgraph "测试套件包" 
        direction TB
        TS[rhosocial-activerecord-testsuite<br/>- 标准化测试合约<br/>- 功能测试<br/>- 真实场景<br/>- 性能基准]
    end

    subgraph "后端开发者职责" 
        direction TB
        PROVIDER[定义 backend_scenario<br/>- 参数化后端类<br/>- 提供配置工厂<br/>- 重置数据库]
        SCHEMA[目录级夹具<br/>- 设置数据库 schema<br/>- 配置测试模型<br/>- 提供共享夹具]
        REPORT[生成兼容性报告<br/>- 运行标准化测试<br/>- 追踪兼容性分数]
    end

    subgraph "测试套件作者职责" 
        direction TB
        TESTDEF[测试定义<br/>- 编写后端无关的<br/>  测试函数<br/>- 定义测试合约<br/>- 提供测试工具]
        MARKER[测试标记<br/>- 标准pytest标记<br/>- 分类系统<br/>- 功能识别]
        UTIL[测试工具<br/>- 共享 conftest 夹具<br/>- 帮助函数<br/>- 声明]
    end

    %% 关系箭头
    MYSQL -.->|使用| TS
    DEFAULT -.->|使用| TS
    PROVIDER -->|履行| TS
    SCHEMA -->|支持| TS
    REPORT -->|验证| TS
    TESTDEF -->|提供| TS
    MARKER -->|组织| TS
    UTIL -->|促进| TS

    style TS fill:#e1f5fe,stroke:#01579b,stroke-width:2px
    style MYSQL fill:#f3e5f5,stroke:#4a148c,stroke-width:2px
    style DEFAULT fill:#f3e5f5,stroke:#4a148c,stroke-width:2px
    style PROVIDER fill:#e8f5e8,stroke:#1b5e20,stroke-width:2px
    style SCHEMA fill:#e8f5e8,stroke:#1b5e20,stroke-width:2px
    style REPORT fill:#e8f5e8,stroke:#1b5e20,stroke-width:2px
    style TESTDEF fill:#fff3e0,stroke:#e65100,stroke-width:2px
    style MARKER fill:#fff3e0,stroke:#e65100,stroke-width:2px
    style UTIL fill:#fff3e0,stroke:#e65100,stroke-width:2px
```

### 测试层架构

```mermaid
graph LR
    subgraph "测试套件层"
        TEST[测试函数<br/>后端无关逻辑]
        IFACE[共享 conftest 与夹具<br/>合约定义]
        CAPS[能力标记<br/>requires_protocol / requires_functions]
    end
    
    subgraph "后端层"
        PROV[backend_scenario +<br/>目录级夹具]
        SCHEMA[SQL Schemas<br/>数据库结构]
        DIALECT[方言<br/>Protocol & 支持的函数]
    end
    
    subgraph "数据库层"
        DB[(数据库<br/>SQLite/MySQL/PostgreSQL)]
    end
    
    TEST -->|使用| IFACE
    TEST -->|需要| CAPS
    IFACE -->|被实现| PROV
    CAPS -->|被检查| DIALECT
    PROV -->|创建| SCHEMA
    PROV -->|配置模型| DIALECT
    SCHEMA -->|执行于| DB
    DIALECT -->|描述| DB
```

### 职责分工

#### 测试套件作者必须：
- 编写后端无关的测试逻辑
- 定义共享夹具与目录声明
- 每个测试体只保留一份；后端只桥接，不复制断言
- 绝不假设后端特定功能
- 绝不在测试中直接写 SQL
- 用 `requires_protocol` / `requires_functions` 记录所需能力

#### 后端开发者必须：
- 定义 `backend_scenario`（唯一必需的契约）
- 提供目录级的 `database` / `schema` 夹具
- 在测试套件需要时创建后端特定的 schema 设置
- 处理数据库连接与清理
- 通过轻量桥接文件把测试套件导入自己的 `tests/` 树

### 夹具职责

后端实现的是夹具层。`backend_scenario` 是参数化夹具：每个参数是一个场景
（后端类、配置工厂、数据库重置）。目录级 `conftest.py` 随后提供：

1. **环境准备**（setup）：
   - 创建数据库 schema（表、索引、约束）
   - 建立数据库连接
   - 用后端特定的实现配置测试模型

2. **环境清理**（teardown）：
   - 删除测试表
   - 正确关闭游标
   - 断开数据库连接

**关键：清理顺序**

必须按正确顺序清理，否则会出现问题：

```
正确顺序：
1. 执行 DROP TABLE（清理数据）
2. 关闭所有游标
3. 断开数据库连接

错误顺序：
1. 先断开连接  ❌
2. 再尝试清理  ❌（连接已经关闭！）
```

**为什么重要：**

不同后端有不同要求：

- **MySQL 异步**：在游标之前关闭连接可能触发 `RuntimeError: Set changed size during iteration`（WeakSet 在迭代中被修改）
- **表冲突**：不删表会导致 "table already exists" 错误
- **数据污染**：不清理会让依赖上下文的测试失败
- **连接问题**：清理不当会留下悬挂连接，耗尽资源

**实现形态：**

```python
@pytest.fixture
def schema(backend_scenario):
    backend = backend_scenario.backend_class(
        connection_config=backend_scenario.make_config("")
    )
    backend.connect()
    try:
        create_tables(backend)
        yield backend
    finally:
        drop_tables(backend)   # 先处理数据
        backend.disconnect()   # 最后断开连接
```

### 分工

| 组件 | 测试套件 | 后端 |
|-----------|-----------|---------|
| 测试逻辑 | ✅ 定义 | 使用 |
| 共享夹具与声明 | ✅ 定义 | 消费 |
| 数据库设置 | 定义契约 | ✅ 实现 |
| 模型配置 | 定义共享模型 | ✅ 提供后端模型 |
| 清理/拆卸 | 定义契约 | ✅ 实现 |
| 能力处理 | 通过 `requires_protocol` / `requires_functions` 定义要求 | ✅ 实现方言协议与函数 |

## [2. 后端开发者入门](#2-后端开发者入门)

要使用此测试套件来验证您的自定义数据库后端，请遵循以下步骤：

### 先决条件

- 一个可工作的数据库后端实现，它继承自 `rhosocial.activerecord.backend.StorageBackend`。
- 您的后端包应该可以在测试环境中安装。
- 您的后端必须定义 `backend_scenario`，并提供测试套件声明的目录级夹具与 schema 设置。

### 安装

在您的后端项目的 `pyproject.toml` 中，将 `rhosocial-activerecord-testsuite` 添加为开发依赖项：

```toml
[project.optional-dependencies]
dev = [
    "rhosocial-activerecord-testsuite",
    "pytest-cov"
]
```