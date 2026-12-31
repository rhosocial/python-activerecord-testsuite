# 配置指南

本文档详细介绍了测试套件的各种配置选项。

## 目录
- [1. ??????](#1-??????)
- [2. 基于能力的测试选择](#2-基于能力的测试选择)

## [1. 后端如何接入](#1-后端如何接入)

共享套件是一个 pytest 插件：它通过 `rhosocial-activerecord-testsuite` 包的
`pytest11` 入口点自动安装，后端只需要依赖该包 —— 不需要 `-p` 参数，也不涉及
provider 接口。

后端用三层薄结构贡献测试树：

1. `tests/conftest.py` 定义 `backend_scenario`：一个参数化夹具，为每种后端类与配置
   （内存、文件、服务器版本……）产出一个场景。
2. 各级目录的 `conftest.py` 星号导入共享套件自己的 conftest，夹具与声明都来自套件。
3. 桥接测试模块星号导入共享测试体：
   `from rhosocial.activerecord.testsuite.feature.<topic>.<group>.test_x import *`。

`backend_scenario` 是后端**唯一**必须实现的契约。套件从不点名后端类、驱动或版本；
每个使用 `database` 夹具的测试都会按后端的场景参数化。

模型夹具分三层：L0 `basic/fixtures/`（模型、适配器、DDL/DML 操作），
L1 `basic/conftest.py`（按目录配置绑定模型句柄），L2 `<group>/conftest.py`
（声明、database、schema）。完整布局见 `feature/basic/README.md` 与
`feature/basic/fixtures/README.md`。

连接信息（host、port、凭据、database）属于后端自己的场景与配置代码，不在测试套件中。

### 目录声明

每个测试目录在 `conftest.py` 中声明一次自己的单元：

```python
DECLARATION = Declaration(
    parallel=True,          # 按场景把本目录测试分组给 xdist
    uses_database=True,     # 本作用域会打开数据库（或完全不打开）
    requires=(...),         # 夹具所依赖的方言回答
    purpose=..., passes_means=..., fails_means=...,
)
```

`parallel=True` 会按 `(directory, scenario)` 添加 `xdist_group`；并行运行必须使用
`--dist=loadgroup`。`uses_database` 默认为 `False`；未声明的作用域若请求
`database` / `schema` / `database_config`，会在收集阶段被拒绝。数据库名由
`feature/` / `benchmark/` 之下的路径推导，因此两个目录不会撞到同一个 schema。

## [2. 基于能力的测试选择](#2-基于能力的测试选择)

### 概述

后端特有的、并非每个数据库都通用的能力，通过**恰好两个**通用的 pytest 装饰器表达，二者均定义在 `rhosocial.activerecord.testsuite.utils`：

| 装饰器 | 标记 | 捕获 |
|-----------|--------|----------|
| `requires_protocol(ProtocolClass, method_name=None)` | `requires_protocol` | 由方言上的 Protocol 类表达的能力（可选特定 `supports_*` 方法）。 |
| `requires_functions(*fn_names)` | `requires_functions` | 由方言的 `suggest_functions().functions` 目录报告为可用的 SQL 函数名表达的能力。 |

二者都会展开为单个 pytest 标记；运行时跳过逻辑位于主题级 `conftest.py` 文件中，通过 `request.node.get_closest_marker(...)` 读取标记。当所需能力不受支持时，测试在该后端上被**跳过**而非失败。

**不要**引入每个功能的别名标记（如 `requires_partition`、`requires_cte`、`requires_json`）。这两个通用装饰器是代码库中唯一的能力标记。

### 声明 Protocol 类要求

```python
from rhosocial.activerecord.backend.dialect.protocols import WindowFunctionSupport
from rhosocial.activerecord.testsuite.utils import requires_protocol

# 协议级要求（任意支持）
@requires_protocol(WindowFunctionSupport)
def test_window_functions(order_fixtures):
    """测试需要窗口函数支持。"""
    pass

# 特定方法要求
@requires_protocol(WindowFunctionSupport, "supports_window_functions")
def test_window_functions(order_fixtures):
    """测试需要 supports_window_functions 能力。"""
    pass
```

### 声明 SQL 函数要求

```python
from rhosocial.activerecord.testsuite.utils import requires_functions

# 单个函数要求
@requires_functions('json_array_insert')
def test_json_insert(json_fixtures):
    """测试需要 json_array_insert SQL 函数。"""
    pass

# 多个函数要求（必须全部受支持）
@requires_functions('json_array_insert', 'jsonb_array_insert')
def test_json_operations(json_fixtures):
    """测试需要多个 JSON SQL 函数。"""
    pass
```

### 能力检查过程

```mermaid
sequenceDiagram
    participant Test as 测试函数
    participant Marker as @requires_protocol / @requires_functions
    participant Conftest as 主题 conftest.py
    participant Dialect as 后端方言
    
    Test->>Marker: 收集（附加标记）
    Conftest->>Dialect: 检查方言 Protocol / suggest_functions().functions
    Dialect-->>Conftest: True / False
    
    alt 能力受支持
        Conftest->>Test: 继续测试
    else 能力不受支持
        Conftest->>Test: pytest.skip(reason)
    end
```

### 运行时 vs 收集时检查

能力检查在**运行时**进行，即目录级夹具配置后端之后，因为后端能力只有在已配置的模型针对某一场景绑定到实时后端之后才可用。

- 主题级 `conftest.py` 在测试执行期间读取标记
  (`request.node.get_closest_marker(...)`)，并内联跳过测试。
- 优先将标记作为「此测试需要能力 X」的**单一事实来源**。不要同时在测试体中再次检查 `supports_X()`；内联 `pytest.skip` 仅用于场景本地条件。

### 夹具 vs 原始对象访问模式

**复合夹具返回模式：**
当夹具返回模型元组（如 `order_fixtures` 返回 `(User, Order, OrderItem)`）时，夹具即使对于单个模型也必须返回元组，以便测试代码可以一致地索引它。

夹具函数因此应始终返回元组：

```python
# 正确 — 始终是元组，即使对于单个模型
def tree_models(scenario):
    Node = configure_node(scenario)
    return (Node,)
```