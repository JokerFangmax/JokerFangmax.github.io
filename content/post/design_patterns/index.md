---
title: "Python 设计模式完全指南：23 种经典模式、真实图解与工程实例"
date: 2026-10-26
tags:
  - Notes
  - Python
  - Design Patterns
categories:
  - Design Patterns
description: "23 种 GoF 设计模式的 Python 实战指南：按创建型/结构型/行为型三类展开，每个模式从「为什么需要」的问题场景出发、配最小可运行 Python 示例与真实框架（PyTorch、Transformers、Diffusers）中的对应实现，含 16 张手绘图解与易混淆模式的对照表。"
---

# Python 设计模式完全指南：23 种经典模式、真实图解与工程实例

> **阅读定位：** 从“为什么需要这个模式”出发，用 Python 示例解释设计意图，而不是死记类图。文章含 **16 张实际绘制的高清图例**，不是 Mermaid 源码或字符画。
>
> **适用对象：** 希望提高 Python 面向对象设计能力，或正在阅读 PyTorch、Transformers、Diffusers 等大型框架源码的读者。

## 一、设计模式到底解决什么问题？

设计模式（Design Pattern）是针对软件设计中反复出现的问题总结出的可复用思路。它不是某个语言特性，也不是要求我们一律采用复杂继承结构的规则。

例如：旧模型只有 `predict(tokens)`，但项目统一调用 `generate(prompt)`，就需要**适配器**；模型已经能正常推理，但还想增加日志和缓存，则可使用**装饰器**。两者看起来都要“包一层”，却在解决完全不同的问题。

GoF（四人帮）提出的 **23 种经典设计模式**通常分为以下三类。

![GoF 23 种设计模式的三大分类](images/01_taxonomy.png)

*图 1：23 种经典设计模式的分类。创建型解决“谁创建”；结构型解决“怎么连接”；行为型解决“怎么协作”。*

| 类型 | 数量 | 主要关注 | 代表模式 |
|---|---:|---|---|
| 创建型 | 5 | 如何创建、配置或复制对象 | 工厂方法、抽象工厂、建造者 |
| 结构型 | 7 | 如何组合已有对象、统一接口 | 适配器、装饰器、代理、外观 |
| 行为型 | 11 | 如何组织算法、事件和状态 | 策略、观察者、状态、责任链 |

**学习建议：** 先把适配器、装饰器、代理、外观、策略和工厂方法区分清楚，再学习其余模式，效率更高。

---

## 二、结构型模式（7 种）

结构型设计模式关注：**已有类的功能并没有错，如何把它们合理地接在一起，而不是不断修改旧代码？**

## 1. 适配器模式（Adapter）

**一句话：** 把已有接口转换成调用方期望的接口。

**问题场景：** 新的模型框架规定所有模型都要实现 `generate(prompt: str) -> str`，但第三方旧模型只能调用 `predict(tokens: list[str]) -> list[str]`。直接修改第三方源码容易破坏兼容性，因此应该在外面增加转换层。

![适配器的接口转换示意图](images/02_adapter.png)

*图 2：适配器同时转换方法名称、输入参数和输出数据格式。*

```python
from typing import Protocol

class TextGenerator(Protocol):
    def generate(self, prompt: str) -> str: ...

class LegacyModel:
    def predict(self, tokens: list[str]) -> list[str]:
        return tokens + ["generated", "text"]

class ModelAdapter:
    def __init__(self, legacy_model):
        self.legacy_model = legacy_model

    def generate(self, prompt: str) -> str:
        tokens = prompt.split()                  # 输入转换
        result = self.legacy_model.predict(tokens)  # 旧接口
        return " ".join(result)                 # 输出转换

def run_model(model: TextGenerator):
    print(model.generate("Hello world"))

run_model(ModelAdapter(LegacyModel()))
# Hello world generated text
```

**逐步理解：** `run_model()` 只依赖 `generate()`；`LegacyModel` 完全不用动；唯一了解新旧接口差异的是 `ModelAdapter`。`Protocol` 表示结构化接口要求，不强制适配器显式继承它。

**适合：** 第三方 API 对接、旧版本迁移、模型推理接口统一、数据集格式适配。

**不适合：** 如果只是想记录日志或增加缓存，那主要是装饰器，而不是适配器。

## 2. 装饰器模式（Decorator）

**一句话：** 在不修改原对象的情况下，通过逐层包装添加功能。

**问题场景：** `BaseModel.generate()` 已经可用，但业务需要日志、缓存、调用计时等功能。把这些逻辑全部放入模型会让其职责越来越混乱；为每个组合都创建新的模型子类也不现实。

![装饰器逐层包装的套娃结构](images/03_decorator.png)

*图 3：包装层共享同一个 `generate()` 接口；外层负责记录日志，中间层负责缓存，最内层才是真实推理。*

```python
class BaseModel:
    def generate(self, prompt):
        print("真实模型推理")
        return prompt.upper()

class CacheDecorator:
    def __init__(self, model):
        self.model = model
        self.cache = {}

    def generate(self, prompt):
        if prompt in self.cache:
            print("命中缓存")
            return self.cache[prompt]
        result = self.model.generate(prompt)
        self.cache[prompt] = result
        return result

class LoggingDecorator:
    def __init__(self, model):
        self.model = model

    def generate(self, prompt):
        print("输入:", prompt)
        result = self.model.generate(prompt)
        print("输出:", result)
        return result

model = LoggingDecorator(CacheDecorator(BaseModel()))
model.generate("hello")   # 第一次：真实推理
model.generate("hello")   # 第二次：命中缓存
```

**关键机制：** 每一层都持有另一个实现相同接口的对象，执行 `self.model.generate()` 时调用会向内部传递；调用前后则可以加入额外逻辑。不同包装层可以自由排列，但**排列顺序可能改变语义**，例如日志包在缓存外面会记录每次调用。

**与 Python 的 `@decorator`：** 函数装饰器语法 `@logger` 实质上相当于 `func = logger(func)`，同样能在不修改原函数的情况下扩展行为。不过 GoF 装饰器模式强调对象组合；两者相关但不完全等同。

```python
from functools import wraps

def logger(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        print("开始")
        result = func(*args, **kwargs)
        print("结束")
        return result
    return wrapper

@logger
def train():
    print("模型训练中")
```

**适合：** 日志、缓存、监控、重试、权限检查。注意包装不等于绝对透明：保留对象类型、异常语义和方法签名有时需要额外工作。

## 3. 代理模式（Proxy）

**一句话：** 用代理对象控制真实对象的访问方式。

**问题场景：** 程序启动时不一定马上用到一个庞大的模型，希望第一次推理时才加载权重。

![延迟加载代理示意图](images/04_proxy.png)

*图 4：调用方只接触代理，代理决定真实模型何时初始化。*

```python
class BigModel:
    def __init__(self):
        print("正在加载大模型...")

    def predict(self, x):
        return x * 2

class LazyModelProxy:
    def __init__(self):
        self.real_model = None

    def predict(self, x):
        if self.real_model is None:
            self.real_model = BigModel()
        return self.real_model.predict(x)

model = LazyModelProxy()
print("程序启动完成")
print(model.predict(10))  # 首次调用才加载模型
print(model.predict(20))  # 复用已有模型
```

**关键机制：** 代理和真实对象暴露相近的接口，但代理先做控制逻辑，再决定是否访问真实对象。

**适合：** 延迟加载、远程调用、权限校验、访问限流。与装饰器最大的差别是：**代理主要控制访问，装饰器主要叠加行为**；实际工程中也可能重合。

## 4. 外观模式（Facade）

**一句话：** 把多个复杂的子系统封装成对外简单、稳定的入口。

**问题场景：** 一个视频预测请求需依次解码视频、编码特征、运行世界模型、渲染结果。调用方不应承担完整的编排逻辑。

![视频生成 Pipeline 外观模式图](images/05_facade.png)

*图 5：业务方只调用 `pipeline.generate()`，而具体子系统的依赖和执行次序交给 Pipeline 管理。*

```python
class VideoPipeline:
    def __init__(self, decoder, encoder, world_model, renderer):
        self.decoder = decoder
        self.encoder = encoder
        self.world_model = world_model
        self.renderer = renderer

    def generate(self, video):
        frames = self.decoder.decode(video)
        features = self.encoder.encode(frames)
        prediction = self.world_model.predict(features)
        return self.renderer.render(prediction)

# 调用者不必了解中间的四个处理步骤：
# output = pipeline.generate(video)
```

**与适配器的差异：** 适配器的主要问题是接口不兼容；外观的主要问题是接口太多、调用路径太复杂。外观不要求底层接口有任何问题。

**适合：** SDK、Pipeline、复杂初始化流程、多服务协调入口。

## 5. 桥接模式（Bridge）

**一句话：** 将两个独立变化的维度分开，通过对象组合自由搭配。

**问题场景：** 通知分为普通和紧急两种级别，发送方式则有邮件、短信、App。用继承创建所有组合，类别数会随着两个维度相乘而增长。

![桥接模式的两个变化维度](images/06_bridge.png)

*图 6：把“通知类型”和“发送渠道”视为两个可分别扩展的维度。*

```python
class EmailSender:
    def send(self, message):
        print("邮件:", message)

class SMSSender:
    def send(self, message):
        print("短信:", message)

class Notification:
    def __init__(self, sender):
        self.sender = sender

    def notify(self, message):
        self.sender.send(message)

class UrgentNotification(Notification):
    def notify(self, message):
        self.sender.send("[紧急] " + message)

notice = UrgentNotification(EmailSender())
notice.notify("服务器异常")
```

**关键机制：** 通知类不继承具体发送器，而是通过 `self.sender` 与其组合。新增 Slack 发送器时不需要创建每一种 `XxxSlackNotification` 子类。

**适合：** 图形类型 × 渲染后端、通知类型 × 发送渠道、设备控制 × 传输协议等。

## 6. 组合模式（Composite）

**一句话：** 单个对象和一组对象都使用相同接口，形成树形递归结构。

**问题场景：** 文件可以获取大小，文件夹也可以获取大小，而且文件夹可以继续包含文件和子文件夹。

![组合模式文件树图](images/07_composite.png)

*图 7：File 是叶节点，Folder 是容器节点，二者都能调用 `size()`。*

```python
class File:
    def __init__(self, name, size):
        self.name = name
        self._size = size

    def size(self):
        return self._size

class Folder:
    def __init__(self, name):
        self.name = name
        self.children = []

    def add(self, item):
        self.children.append(item)

    def size(self):
        return sum(item.size() for item in self.children)

root = Folder("project")
root.add(File("main.py", 100))
root.add(File("config.py", 50))

dataset = Folder("dataset")
dataset.add(File("train.csv", 1000))
dataset.add(File("test.csv", 500))
root.add(dataset)

print(root.size())  # 1650
```

**关键机制：** `Folder.size()` 并不关心子节点是 `File` 还是 `Folder`，递归地调用统一的 `size()` 即可。

**适合：** UI 组件树、文件系统、抽象语法树、场景树。与装饰器不同，组合模式强调“一对多的树形聚合”，装饰器通常是一层套一层的链。

## 7. 享元模式（Flyweight）

**一句话：** 把大量对象重复出现的部分共享，避免每个对象都独立存储。

**问题场景：** 在文本渲染系统中，一万个字符可能拥有完全相同的字体、字号、颜色，只有字符内容与位置不同。

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class TextStyle:
    font: str
    size: int
    color: str

@dataclass
class Glyph:
    char: str
    x: int
    y: int
    style: TextStyle

shared_style = TextStyle("Arial", 12, "black")
a = Glyph("A", 0, 0, shared_style)
b = Glyph("B", 10, 0, shared_style)
print(a.style is b.style)  # True
```

**关键机制：** 把字体样式当作内部可共享状态，把位置等变化数据当作外部状态。共享对象应尽可能保持不可变，避免一个使用者的修改影响其他使用者。

**适合：** 大规模字符渲染、地图瓦片、游戏对象、重复图元。

---

## 三、创建型模式（5 种）

创建型模式解决：**谁负责实例化对象？如何屏蔽复杂创建细节？如何保证对象成组、按步骤或通过复制构造？**

## 8. 工厂方法模式（Factory Method）

**一句话：** 在基类中声明创建对象的接口，把具体创建哪种产品交给子类。

初学者还经常遇到“简单工厂”，两者要区分：简单工厂是常用设计习惯，不在经典 23 种之内。

![简单工厂与工厂方法区别](images/08_factory.png)

*图 8：简单工厂用集中分支创建对象；工厂方法让不同创建者子类负责各自的对象。*

**简单工厂：**

```python
class CSVLoader:
    def load(self):
        return "CSV 数据"

class JSONLoader:
    def load(self):
        return "JSON 数据"

def create_loader(format_type):
    if format_type == "csv":
        return CSVLoader()
    if format_type == "json":
        return JSONLoader()
    raise ValueError("不支持的数据格式")

loader = create_loader("csv")
print(loader.load())
```

**工厂方法：**

```python
from abc import ABC, abstractmethod

class DataPipeline(ABC):
    @abstractmethod
    def create_loader(self):
        pass

    def run(self):
        loader = self.create_loader()
        print("处理数据:", loader.load())

class CSVPipeline(DataPipeline):
    def create_loader(self):
        return CSVLoader()

class JSONPipeline(DataPipeline):
    def create_loader(self):
        return JSONLoader()

CSVPipeline().run()
```

**为什么这样做：** `DataPipeline.run()` 保留稳定的处理流程，但将“生产哪一种 Loader”的决定推迟到具体子类。新增一个处理分支时，不必修改基类中的复杂 `if-else`。

**取舍：** 如果只有两三个简单对象，工厂函数已经足够；当创建流程和子类扩展很重要时，再考虑经典工厂方法。

## 9. 抽象工厂模式（Abstract Factory）

**一句话：** 创建一整套相互匹配的产品，而不是只创建一个对象。

**问题场景：** UI 有 Windows 和 macOS 两种风格，每种风格都要同时创建按钮和输入框。

```python
class WindowsFactory:
    def create_button(self):
        return "Windows Button"
    def create_input(self):
        return "Windows Input"

class MacFactory:
    def create_button(self):
        return "Mac Button"
    def create_input(self):
        return "Mac Input"

def build_ui(factory):
    print(factory.create_button())
    print(factory.create_input())

build_ui(MacFactory())
```

**关键机制：** `MacFactory` 一次负责同一风格下的多个产品，避免生成不兼容的组件组合。严格的 GoF 写法还会声明抽象工厂接口、按钮接口、输入框接口，此处为了突出思想而简化。

**适合：** 多平台 UI、多云平台配套资源、数据库驱动家族等。

## 10. 建造者模式（Builder）

**一句话：** 分阶段构建复杂对象，把组装过程与最终对象分离。

**问题场景：** 训练配置包含不同优化器、学习率、batch size 等设置，而且部分步骤需要按顺序执行或验证。

```python
class TrainingConfig:
    def __init__(self):
        self.learning_rate = 0.001
        self.batch_size = 32
        self.optimizer = "Adam"

class ConfigBuilder:
    def __init__(self):
        self.config = TrainingConfig()

    def set_lr(self, lr):
        self.config.learning_rate = lr
        return self

    def set_batch_size(self, size):
        self.config.batch_size = size
        return self

    def set_optimizer(self, optimizer):
        self.config.optimizer = optimizer
        return self

    def build(self):
        result = self.config
        self.config = TrainingConfig()
        return result

config = (ConfigBuilder()
          .set_lr(0.0001)
          .set_batch_size(16)
          .set_optimizer("SGD")
          .build())
```

**关键机制：** 每个 `set_xxx()` 返回 `self`，所以可以链式调用。`build()` 将完成的对象交出去，并重置内部待构建对象，避免后续修改污染已构建结果。

**取舍：** 对简单配置，Python 的关键字参数或 `@dataclass` 往往更合适；只有对象创建本身足够复杂时，Builder 才真正有价值。

## 11. 单例模式（Singleton）

**一句话：** 在约定作用域里保证只有一个共享实例。

```python
class ConfigManager:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

config1 = ConfigManager()
config2 = ConfigManager()
print(config1 is config2)  # True
```

**关键机制：** `__new__()` 负责创建对象，重复调用时返回同一实例；而 `__init__()` 负责初始化对象，两者是不同阶段。

**注意：** 这只是教学版本，不保证线程安全，也没有解决继承、重复初始化等边界问题。Python 模块本身就有导入缓存机制，很多全局配置不必专门创建 Singleton 类。全局状态会增加测试难度，切勿滥用。

## 12. 原型模式（Prototype）

**一句话：** 根据现有对象复制出新的对象，避免从头重建。

```python
import copy

base_config = {
    "optimizer": "Adam",
    "model": {"layers": 12, "hidden_size": 768}
}

new_config = copy.deepcopy(base_config)
new_config["model"]["layers"] = 24

print(base_config["model"]["layers"])  # 12
print(new_config["model"]["layers"])   # 24
```

**浅拷贝 vs 深拷贝：** `copy.copy()` 创建外层新对象，但内部可变对象通常仍共享；`copy.deepcopy()` 会递归复制可复制的内部对象。

**注意：** 真实 GPU 大模型、文件句柄、锁、外部连接等不一定适合深拷贝。在机器学习中，复制完整模型可能显著增加内存使用。

---

## 四、行为型模式（11 种）

行为型模式关注：**算法如何切换、对象如何通知彼此、状态如何流转、处理流程如何扩展？**

## 13. 策略模式（Strategy）

**一句话：** 把可相互替换的算法封装为统一接口，让调用方只关心结果。

**问题场景：** 购物车会根据用户类型采用不同优惠算法；持续在 `checkout()` 中增加 `if-else` 会让它承担越来越多的折扣细节。

![策略模式不同算法共享统一接口](images/09_strategy.png)

*图 9：购物车只依赖抽象的 `calculate()` 能力，实际策略可动态替换。*

```python
class NormalStrategy:
    def calculate(self, price):
        return price

class StudentStrategy:
    def calculate(self, price):
        return price * 0.9

class VIPStrategy:
    def calculate(self, price):
        return price * 0.8

class ShoppingCart:
    def __init__(self, strategy):
        self.strategy = strategy

    def checkout(self, price):
        return self.strategy.calculate(price)

cart = ShoppingCart(StudentStrategy())
print(cart.checkout(100))  # 90.0
```

**关键机制：** `ShoppingCart` 永远调用 `strategy.calculate()`，但外部传入的策略对象决定具体算法。系统仍需要在某处选择策略，不过算法实现与调用逻辑已经解耦。

**Python 的简化写法：** 简单策略直接传入函数即可，没必要创建大量类。

```python
def student(price):
    return price * 0.9

def checkout(price, strategy):
    return strategy(price)

print(checkout(100, student))  # 90.0
```

**适合：** 采样算法、损失函数、数据增强策略、优化规则、搜索策略。

## 14. 观察者模式（Observer）

**一句话：** 对象发生事件时，通知所有订阅者，而不必直接依赖每个订阅者的实现。

![观察者模式一对多通知](images/10_observer.png)

*图 10：一个订单支付事件可以同时触发库存更新、邮件通知和日志。*

```python
class Order:
    def __init__(self):
        self.observers = []

    def subscribe(self, observer):
        self.observers.append(observer)

    def pay(self):
        print("订单支付成功")
        for observer in self.observers:
            observer()

def update_inventory():
    print("更新库存")

def send_email():
    print("发送邮件")

def write_log():
    print("记录日志")

order = Order()
order.subscribe(update_inventory)
order.subscribe(send_email)
order.subscribe(write_log)
order.pay()
```

**关键机制：** `Order` 只维护一个观察者列表，在 `pay()` 时进行通知。新增积分系统时注册一个新的观察者即可，订单模块不需要引入积分模块的类。

**适合：** GUI 事件、训练 Callback、监控告警、状态变更通知。

**容易混淆：** 发布订阅模式可能进一步引入事件总线或消息代理，使发送者甚至不知道订阅者列表；两者相关但不完全等同。

## 15. 模板方法模式（Template Method）

**一句话：** 父类定义固定的算法骨架，让子类填充其中变化的步骤。

![模板方法算法骨架](images/11_template.png)

*图 11：准备数据和保存模型由父类统一处理，不同 Trainer 自定义每个 epoch 的训练方式。*

```python
from abc import ABC, abstractmethod

class Trainer(ABC):
    def train(self):
        self.prepare_data()
        for epoch in range(3):
            self.train_epoch(epoch)
        self.save_model()

    def prepare_data(self):
        print("准备数据")

    @abstractmethod
    def train_epoch(self, epoch):
        pass

    def save_model(self):
        print("保存模型")

class CNNTrainer(Trainer):
    def train_epoch(self, epoch):
        print(f"训练 CNN: Epoch {epoch}")

class TransformerTrainer(Trainer):
    def train_epoch(self, epoch):
        print(f"训练 Transformer: Epoch {epoch}")

TransformerTrainer().train()
```

**关键机制：** `train()` 固定执行顺序，`train_epoch()` 是留给子类的可扩展点。模板方法的重点是**算法骨架不变**，而策略模式重点是**整体算法或独立行为可替换**。

## 16. 命令模式（Command）

**一句话：** 把操作封装成带统一方法的对象，方便管理执行历史、撤销、排队和重试。

![命令模式的职责分工](images/14_command.png)

*图 12：命令管理器管理操作对象，而不需要理解操作如何修改具体文档。*

```python
class Document:
    def __init__(self):
        self.text = ""

class AppendCommand:
    def __init__(self, document, content):
        self.document = document
        self.content = content
        self.previous_text = None

    def execute(self):
        self.previous_text = self.document.text
        self.document.text += self.content

    def undo(self):
        if self.previous_text is None:
            raise RuntimeError("命令尚未执行")
        self.document.text = self.previous_text

class CommandManager:
    def __init__(self):
        self.history = []

    def execute(self, command):
        command.execute()
        self.history.append(command)

    def undo(self):
        if self.history:
            self.history.pop().undo()

doc = Document()
manager = CommandManager()
manager.execute(AppendCommand(doc, "Hello"))
manager.execute(AppendCommand(doc, " World"))
print(doc.text)  # Hello World
manager.undo()
print(doc.text)  # Hello
```

**关键机制：** 操作成为拥有 `execute()`、`undo()` 方法的对象。统一管理操作历史比把撤销细节散落在编辑器各处更容易扩展。

**适合：** 编辑器撤销、作业队列、任务调度、机器人动作队列。

## 17. 状态模式（State）

**一句话：** 对象的当前状态决定它能执行什么操作，以及如何转移到下个状态。

![文章从草稿到审核再到发布的状态流转](images/13_state.png)

*图 13：行为约束与状态转换规则围绕当前状态组织，而不是分散在庞大的条件判断中。*

```python
class DraftState:
    def submit(self, article):
        print("提交审核")
        article.state = ReviewState()

class ReviewState:
    def publish(self, article):
        print("文章发布成功")
        article.state = PublishedState()

class PublishedState:
    pass

class Article:
    def __init__(self):
        self.state = DraftState()

    def submit(self):
        if not hasattr(self.state, "submit"):
            raise ValueError("当前状态不能提交")
        self.state.submit(self)

    def publish(self):
        if not hasattr(self.state, "publish"):
            raise ValueError("当前状态不能发布")
        self.state.publish(self)

article = Article()
article.submit()
article.publish()
```

**说明：** 示例为了简洁用 `hasattr()` 判断支持的操作；正式项目通常让所有状态实现公共接口，并显式处理不合法的状态转换。

**与策略模式的区别：** 策略通常由调用方选择“用哪个算法”；状态则由对象内部状态及转换规则决定“现在允许做什么”。

## 18. 责任链模式（Chain of Responsibility）

**一句话：** 让请求依次经过多个处理器，每层只处理自身负责的规则。

![责任链逐层校验示意图](images/12_chain.png)

*图 14：认证、参数、权限三层顺序校验；任何一层失败都可以终止处理。*

```python
class Handler:
    def __init__(self, next_handler=None):
        self.next_handler = next_handler

    def handle(self, request):
        if self.next_handler:
            return self.next_handler.handle(request)
        return "请求通过"

class AuthHandler(Handler):
    def handle(self, request):
        if not request.get("token"):
            return "认证失败"
        return super().handle(request)

class ParameterHandler(Handler):
    def handle(self, request):
        if "data" not in request:
            return "参数错误"
        return super().handle(request)

class PermissionHandler(Handler):
    def handle(self, request):
        if not request.get("admin"):
            return "权限不足"
        return super().handle(request)

chain = AuthHandler(ParameterHandler(PermissionHandler()))
request = {"token": "abc", "data": "hello", "admin": True}
print(chain.handle(request))  # 请求通过
```

**关键机制：** 每一层先判断当前请求；若不能继续则直接返回，若通过则交给 `next_handler`。处理器可独立增减，但要注意**顺序会影响结果**。

**适合：** Web 中间件、鉴权、审批流程、请求过滤。

## 19. 迭代器模式（Iterator）

**一句话：** 提供统一的集合遍历方式，不暴露内部的存储与读取细节。

```python
class BatchDataset:
    def __init__(self, data, batch_size):
        self.data = data
        self.batch_size = batch_size

    def __iter__(self):
        for i in range(0, len(self.data), self.batch_size):
            yield self.data[i:i + self.batch_size]

dataset = BatchDataset(list(range(10)), batch_size=3)
for batch in dataset:
    print(batch)
# [0, 1, 2]
# [3, 4, 5]
# [6, 7, 8]
# [9]
```

**原理：** `for` 会通过 `iter(obj)` 获取迭代器，再重复调用 `next()`，直到抛出 `StopIteration`。Python 的生成器 `yield` 自动支持这个协议。

**与 PyTorch：** `DataLoader` 提供可迭代的批量数据，而映射式 `Dataset` 通常通过 `__getitem__()` 暴露按索引访问。不要把两者的职责混为一谈。

## 20. 中介者模式（Mediator）

**一句话：** 多个对象通过一个协调者交互，避免每个对象直接连接所有其他对象。

```python
class ChatRoom:
    def __init__(self):
        self.users = []

    def join(self, user):
        self.users.append(user)

    def send(self, sender, message):
        for user in self.users:
            if user is not sender:
                user.receive(message)

class User:
    def __init__(self, name, room):
        self.name = name
        self.room = room
        room.join(self)

    def send(self, message):
        self.room.send(self, message)

    def receive(self, message):
        print(self.name, "收到:", message)

room = ChatRoom()
alice = User("Alice", room)
bob = User("Bob", room)
alice.send("Hello")   # Bob 收到: Hello
```

**关键机制：** Alice 不持有 Bob 的引用，所有通信都交给聊天室中介。适合交互规则复杂的多组件协作系统，如 GUI 对话框或聊天服务。

## 21. 备忘录模式（Memento）

**一句话：** 保存对象当前状态的快照，之后可以恢复，而不必直接暴露修改内部状态的细节。

```python
class Editor:
    def __init__(self):
        self.text = ""

    def write(self, content):
        self.text += content

    def save(self):
        return self.text

    def restore(self, snapshot):
        self.text = snapshot

editor = Editor()
editor.write("Hello")
snapshot = editor.save()
editor.write(" World")
print(editor.text)  # Hello World
editor.restore(snapshot)
print(editor.text)  # Hello
```

**与命令模式区别：** 命令记录“做过什么操作”，备忘录记录“某个时刻是什么状态”。若状态很大，保存全部快照可能非常耗内存，可以采用增量快照或与操作日志结合。

## 22. 访问者模式（Visitor）

**一句话：** 对象结构比较稳定但希望不断增加新操作时，把操作放入独立访问者。

```python
class Circle:
    def __init__(self, radius):
        self.radius = radius

    def accept(self, visitor):
        return visitor.visit_circle(self)

class Rectangle:
    def __init__(self, width, height):
        self.width = width
        self.height = height

    def accept(self, visitor):
        return visitor.visit_rectangle(self)

class AreaVisitor:
    def visit_circle(self, circle):
        return 3.14 * circle.radius ** 2

    def visit_rectangle(self, rectangle):
        return rectangle.width * rectangle.height

shapes = [Circle(2), Rectangle(3, 4)]
for shape in shapes:
    print(shape.accept(AreaVisitor()))  # 12.56、12
```

**关键机制：** `accept(visitor)` 把自身交给访问者，访问者根据节点具体类型执行相应的 `visit_xxx()`。新增求周长操作容易，但新增一种图形往往要让所有访问者支持新节点。

**适合：** 编译器 AST、文档结构、稳定类型系统上的多种分析操作。

## 23. 解释器模式（Interpreter）

**一句话：** 用表达式对象组成树，让每个节点递归解释和计算自身。

![解释器模式的算术表达式树](images/15_interpreter.png)

*图 15：表达式 `1 + (2 + 3)` 被拆成 `Add` 和 `Number` 节点，每个节点实现 `interpret()`。*

```python
class Number:
    def __init__(self, value):
        self.value = value

    def interpret(self):
        return self.value

class Add:
    def __init__(self, left, right):
        self.left = left
        self.right = right

    def interpret(self):
        return self.left.interpret() + self.right.interpret()

expression = Add(Number(1), Add(Number(2), Number(3)))
print(expression.interpret())  # 6
```

**关键机制：** `Number` 是终结表达式，`Add` 是由其他表达式组成的非终结表达式。这里直接构建表达式树，并不包含字符串解析器；复杂语言通常应使用成熟的语法分析工具。

---

## 五、最容易混淆的模式：放在一起比较

### 5.1 适配器 vs 装饰器 vs 代理 vs 外观

| 模式 | 主要问题 | 对同一个视频模型的应用 |
|---|---|---|
| 适配器 | 接口不一致 | 让 `predict(tokens)` 兼容 `generate(prompt)` |
| 装饰器 | 需要附加功能 | 增加日志、缓存、计时 |
| 代理 | 需要控制访问 | 第一次调用才加载权重 |
| 外观 | 底层调用太复杂 | `pipeline.generate(video)` 统一多步处理 |

**判断技巧：** 问“包这一层到底为了什么？”若是转换接口，优先想适配器；若是叠加功能，想装饰器；若是控制访问，想代理；若是简化子系统，想外观。

### 5.2 策略 vs 模板方法 vs 状态

| 模式 | 变化来自哪里？ | 主要手段 |
|---|---|---|
| 策略 | 外部希望切换算法 | 组合，注入可替换策略 |
| 模板方法 | 固定流程里某些步骤不同 | 继承，覆写扩展点 |
| 状态 | 对象当前状态变化 | 状态对象、合法状态迁移 |

- 选择 SGD 或 Adam：偏策略。
- 一个 Trainer 固定执行“准备 → 训练 → 保存”：偏模板方法。
- 作业从 Pending → Running → Completed：偏状态。

### 5.3 工厂 vs 策略

工厂回答的是：**“创建哪个对象？”**

策略回答的是：**“执行哪一种算法？”**

两者可以组合：先通过工厂按配置创建策略，再将策略注入训练器。

### 5.4 组合 vs 装饰器

组合模式通常形成一棵树，一个容器包含多个子节点；装饰器模式通常构成一条嵌套链，一层包装另一层。两者都能保持统一接口，但目标不同。

---

## 六、在实际机器学习项目中如何组合使用？

现在把学过的模式应用到一个完整的推理系统：

1. **外观：** 对外只暴露 `pipeline.generate()`。
2. **工厂：** 根据配置构建不同的模型或组件。
3. **适配器：** 把不同模型的推理调用统一起来。
4. **代理：** 推迟庞大模型的加载。
5. **装饰器：** 在模型外添加日志和缓存。
6. **策略：** 选择不同的采样算法。

![设计模式组合成的模型推理系统](images/16_full_system.png)

*图 16：多个模式可以组合使用。此图说明模块责任划分，不要求每个真实项目都增加这些层。*

这里最值得理解的不是类名，而是每个部分负责隔离何种变化：

- 模型种类经常变：工厂隔离创建逻辑。
- 模型 API 来自不同来源：适配器隔离接口差异。
- 推理启动成本高：代理隔离初始化时机。
- 日志、缓存属于横切需求：装饰器隔离附加能力。
- 采样算法可能替换：策略隔离算法实现。
- 业务程序不想了解以上细节：外观隔离整体复杂度。

**重要提醒：** 模式越多不意味着架构越好。如果项目只有一个模型、一个采样函数，并且没有复杂接口差异，直接调用函数通常更合理。

---

## 七、Python 开发中不必照搬 GoF 类图

Python 支持函数是一等对象、生成器、模块级状态、鸭子类型和 `dataclass`。因此很多经典模式都可以简化。

| 经典模式 | 常见 Python 实现方式 |
|---|---|
| 策略 | 直接传函数或可调用对象 |
| 工厂 | 工厂函数、类型注册表 |
| 装饰器 | `@decorator`、类包装 |
| 迭代器 | `__iter__()`、`yield` |
| 单例 | 模块级共享实例 |
| 建造者 | 关键字参数、链式方法、`dataclass` |
| 观察者 | Callback 列表、事件系统 |
| 适配器 | 包装类、参数转换函数 |

例如简单策略不一定需要抽象基类和多个子类：

```python
def sample(x, algorithm):
    return algorithm(x)
```

只要外部算法可以独立替换，设计目的就已经成立。

---

## 八、设计模式选型速查表

| 当前遇到的问题 | 优先考虑 |
|---|---|
| 第三方 API 不兼容 | 适配器 |
| 不改原逻辑却要增加日志/缓存 | 装饰器 |
| 按需加载或控制访问 | 代理 |
| 多个组件调用顺序复杂 | 外观 |
| 两个维度需要独立扩展 | 桥接 |
| 树形节点需要统一操作 | 组合 |
| 大量对象拥有重复属性 | 享元 |
| 希望把创建逻辑从业务中移走 | 简单工厂 / 工厂方法 |
| 一次创建一套相互匹配的产品 | 抽象工厂 |
| 对象要按复杂步骤构建 | 建造者 |
| 需要一个约定范围内的共享实例 | 单例（谨慎） |
| 根据模板复制对象 | 原型 |
| 希望动态切换不同算法 | 策略 |
| 一个事件通知多个监听者 | 观察者 |
| 主流程固定，个别步骤可变 | 模板方法 |
| 操作要记录、排队、撤销 | 命令 |
| 不同状态下行为不同 | 状态 |
| 请求经过顺序处理的关卡 | 责任链 |
| 集合需要统一遍历 | 迭代器 |
| 多个对象交互过于复杂 | 中介者 |
| 保存 / 恢复内部状态 | 备忘录 |
| 稳定结构上不断添加新操作 | 访问者 |
| 自定义简单表达式语言 | 解释器 |

---

## 九、真正重要的设计原则

**（1）优先组合，而不是无意义地增加继承层级。** 策略、装饰器、适配器都展示了如何用组合隔离变化。但如果存在稳定的“是一种”关系，继承仍然有价值。

**（2）面向接口，而不是紧耦合具体实现。** `run_model(model)` 只依赖模型满足的调用约定，不应无故依赖特定模型的全部内部结构。

**（3）对扩展开放，对修改关闭。** 新增算法、监听者、装饰层时，尽量不破坏已有模块。注意，这不是“永远不能修改代码”的绝对规则。

**（4）单一职责。** 训练器应聚焦训练逻辑；日志、缓存、接口转换可以在需求复杂时交给专门组件。切勿为了拆分而制造过多无意义的类。

## 十、推荐学习路线

**第一阶段（优先）：** 适配器 → 装饰器 → 工厂方法 → 策略 → 观察者 → 模板方法。

**第二阶段（框架源码）：** 代理 → 外观 → 组合 → 责任链 → 状态 → 迭代器。

**第三阶段（复杂系统）：** 抽象工厂、建造者、单例、原型、桥接、享元、命令、中介者、备忘录、访问者、解释器。

## 十一、总结

23 种设计模式并不是必须同时使用的“模板工具箱”。更有价值的训练是阅读源码时反复追问：

1. **这个类为什么存在？** 它隔离了什么变化？
2. **如果拿掉它，哪些调用方会受到影响？**
3. **以后新增一个需求时，应该扩展哪里，还是必须到处修改？**

当我们能够回答这些问题，就逐渐从“记住设计模式的名字”走向“理解软件为什么这样设计”。

> **最终原则：模式应该让软件更清晰、更稳定、更容易扩展；如果引入一个模式反而让简单问题变复杂，就应该考虑更直接的方案。**
