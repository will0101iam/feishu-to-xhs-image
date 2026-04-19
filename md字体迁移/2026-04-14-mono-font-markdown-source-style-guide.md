# Circleloop 单宽字体与 Markdown 源码风迁移指南

**文档状态：** 当前会话说明文档  
**最后更新：** 2026-04-14  
**项目：** `circleloop`  
**用途：** 总结当前项目为什么看起来像 Markdown 源码，以及如何在另一台 Mac 的项目里复用同样的字体与样式思路

---

## 1. 先说结论

`circleloop` 现在之所以看起来很像“原始 Markdown 源码”或“README 的源码视图”，并不是只靠某一个字体实现的，而是几件事叠加出来的：

1. 关键阅读区域使用了单宽字体
2. 文本采用 `white-space: pre-wrap`，保留原始换行感
3. 行高偏大，阅读节奏更像源码而不是卡片 UI
4. 颜色压到黑白，减少视觉装饰
5. 边框、圆角、阴影都尽量收敛，让注意力回到文字本身

所以如果你想在另一台 Mac 的项目里复现这种感觉，重点不是“找到某一个神秘字体”，而是要把：

- 字体
- 排版
- 空白策略
- 颜色
- 边框语言

一起迁移过去。

---

## 2. 当前项目实际用的是什么字体

当前项目的单宽字体变量定义在 [index.css](file:///Users/bytedance/Desktop/1400/circleloop/src/index.css#L14-L18)：

```css
:root {
  --sans: system-ui, 'Segoe UI', Roboto, sans-serif;
  --heading: system-ui, 'Segoe UI', Roboto, sans-serif;
  --mono: ui-monospace, Consolas, monospace;
}
```

也就是说，`circleloop` 现在并没有把字体写死成某一个名字，例如 `Menlo` 或 `SF Mono`。

它的做法是：

- 默认正文仍然允许使用系统无衬线字体
- 需要“源码感”的区域统一走 `--mono`
- `--mono` 优先使用 `ui-monospace`
- 如果平台不支持或命中不到，再回退到 `Consolas`
- 再不行就退回浏览器默认 `monospace`

### 这在 Mac 上通常意味着什么

在 macOS 上，`ui-monospace` 通常会落到系统单宽字体风格，因此整体观感会很像：

- 编辑器里的代码字体
- GitHub 原始源码页
- 终端
- 原始 Markdown 文本

它的优点是：

- 不依赖你手动安装特定字体
- 跨机器迁移更稳
- 浏览器会尽量选择平台原生最合适的单宽字体

它的限制是：

- 不同 macOS 版本、浏览器、系统字体环境下，最终命中的具体字体不一定完全一样
- 你得到的是“同类风格”，不一定是“逐像素完全相同”

---

## 3. 当前项目里哪些地方在使用这个单宽字体

当前项目里，单宽字体不是只用在一处，而是作为“源码风语言”在多个区域出现。

### 3.1 全局单宽变量

定义位置：

- [index.css](file:///Users/bytedance/Desktop/1400/circleloop/src/index.css#L14-L18)

### 3.2 消息正文

消息区是最像 Markdown 源码的关键原因之一，样式在 [App.css](file:///Users/bytedance/Desktop/1400/circleloop/src/App.css#L669-L673)：

```css
.mira-msg-body {
  font: 14px/1.72 var(--mono);
  color: #000000;
  white-space: pre-wrap;
}
```

这里有三个关键点：

- `font: 14px/1.72 var(--mono)`：使用单宽字体，并给了比较舒展的行高
- `color: #000000`：纯黑文本
- `white-space: pre-wrap`：保留换行和文本块的原始感

### 3.3 工具名与时间戳

工具名直接走单宽字体，见 [App.css](file:///Users/bytedance/Desktop/1400/circleloop/src/App.css#L947-L950)：

```css
.mira-tool-name {
  font-family: var(--mono);
  font-size: 12px;
}
```

时间戳和路径等内容则通过 `.mira-mono` 类走单宽字体，类定义在 [App.css](file:///Users/bytedance/Desktop/1400/circleloop/src/App.css#L520-L522)：

```css
.mira-mono {
  font-family: var(--mono);
}
```

### 3.4 菜单、提示、标签

一些辅助信息也刻意统一成单宽风格，例如：

- 菜单项：[App.css](file:///Users/bytedance/Desktop/1400/circleloop/src/App.css#L190-L201)
- tooltip：[App.css](file:///Users/bytedance/Desktop/1400/circleloop/src/App.css#L653-L666)
- `code` 标签：[index.css](file:///Users/bytedance/Desktop/1400/circleloop/src/index.css#L97-L103)

这样做的效果是：整个应用在“阅读语言”上比较一致，不会正文像源码、但工具行和提示又像另一套设计系统。

---

## 4. 为什么它会看起来像 Markdown 源码

如果只把字体换成单宽，但别的都不动，通常只会得到“有点像代码”，不会真正像 Markdown 源码。

真正把观感拉过去的，是下面这组组合拳。

### 4.1 单宽字体

单宽字体会让每个字符占据更稳定的水平节奏，所以：

- 段落更像纯文本
- 列表更像源码块
- 工具名、时间戳、路径更像命令行信息

### 4.2 保留换行

`white-space: pre-wrap` 很重要。

如果没有它，文本会像普通网页段落那样自动回流，你看到的就会更像文章，而不是“源文本”。

### 4.3 行高偏松

当前消息体的 `line-height` 是 `1.72`。

这不是代码编辑器那种很紧的代码行距，而是更接近“适合阅读的源码风”。

所以它保留了源码感，但不会太挤。

### 4.4 黑白配色

当前风格里，大量区域直接用：

- 白底
- 黑字
- 黑边框

这样会减少 UI 装饰，把视觉重心放到文字纹理上。

### 4.5 去卡片化

如果保留大量：

- 彩色背景
- 圆角卡片
- 阴影层级
- 渐变

即便用了单宽字体，整体也还是会像产品 UI，而不是 Markdown 源码。

---

## 5. 在另一台 Mac 上最稳的复用方法

如果你的目标是“风格接近当前项目”，我推荐继续使用和现在一样的策略：

```css
:root {
  --mono: ui-monospace, Consolas, monospace;
}
```

优点：

- 最省心
- 不要求新机器安装额外字体
- 跨机器容错好

如果你的目标是“尽量更接近 Mac 原生代码字体观感”，可以用更明确一点的版本：

```css
:root {
  --mono: 'SF Mono', Monaco, Menlo, Consolas, 'Liberation Mono', monospace;
}
```

这个版本的特点是：

- 在 Mac 上更容易命中接近开发者熟悉的单宽字体
- 在非 Mac 上也还有合理回退

但要注意：

- 浏览器对 `SF Mono` 的可用性不一定完全一致
- 不同机器最终命中的字体仍可能略有差异

所以如果你追求的是“稳定复现风格”，优先推荐 `ui-monospace`
如果你追求的是“更像典型 Mac 开发环境里的代码字体”，可以试第二种写法

---

## 6. 可直接复制到项目里的最小配置

下面给一份最小可用模板。你可以直接放进另一个项目。

### 6.1 全局字体变量

```css
:root {
  --sans: system-ui, 'Segoe UI', Roboto, sans-serif;
  --mono: ui-monospace, Consolas, monospace;
}
```

### 6.2 让正文区域像 Markdown 源码

```css
.md-source-body {
  font: 14px/1.72 var(--mono);
  color: #000;
  white-space: pre-wrap;
}
```

### 6.3 让辅助信息也统一成源码风

```css
.mono-inline,
.mono-meta,
.mono-path,
.mono-tool {
  font-family: var(--mono);
}
```

### 6.4 基础黑白风

```css
body {
  background: #fff;
  color: #000;
}

.panel,
.row,
.toolbar,
.composer {
  background: #fff;
  color: #000;
  border-color: #000;
  border-radius: 0;
  box-shadow: none;
}
```

---

## 7. 如果想更像 GitHub 原始源码页，可以再加什么

如果你希望更靠近“GitHub README 源码”或“编辑器里的原始 Markdown 文本区”，可以再补下面这些规则。

### 7.1 收紧字体种类

尽量少用第三种字体。

建议只保留：

- 一个无衬线字体给壳层 UI
- 一个单宽字体给正文与运行信息

### 7.2 收敛颜色

尽量少用彩色语义层。

建议优先使用：

- `#ffffff`
- `#000000`
- 少量灰阶

### 7.3 去掉过强装饰

尽量避免：

- 过大的圆角
- 模糊阴影
- 渐变背景
- 彩色 hover 底色

### 7.4 保留源文本感

如果你的正文是 LLM 输出文本，建议保留：

```css
white-space: pre-wrap;
word-break: break-word;
```

这样更容易保留“文本块”而不是“网页排版感”。

---

## 8. 最推荐的迁移方案

如果你问我“在另一台 Mac 上，最推荐怎么抄”，我的建议是：

### 方案 A：完全沿用当前项目策略

```css
:root {
  --mono: ui-monospace, Consolas, monospace;
}

.md-source-body {
  font: 14px/1.72 var(--mono);
  white-space: pre-wrap;
  color: #000;
}
```

适合：

- 想最快复用
- 不想折腾字体安装
- 只追求风格相近

### 方案 B：稍微更偏 Mac 开发者字体风格

```css
:root {
  --mono: 'SF Mono', Monaco, Menlo, Consolas, monospace;
}

.md-source-body {
  font: 14px/1.72 var(--mono);
  white-space: pre-wrap;
  color: #000;
}
```

适合：

- 明确只跑在 Mac 上
- 想更接近典型 macOS 代码字体观感

如果没有特别理由，我仍然推荐优先从 `方案 A` 开始。

---

## 9. 常见误区

### 误区 1：只改字体，不改排版

只把字体换成单宽，不改 `line-height` 和 `white-space`，通常不会真的像 Markdown 源码。

### 误区 2：把所有地方都强制单宽

如果整站所有文字都变成单宽，可能会损失一部分 UI 可读性。

更稳的做法是：

- 壳层 UI 保留无衬线
- 关键阅读区、运行态信息、路径、工具名使用单宽

### 误区 3：为了“像源码”保留太多装饰

彩色背景、强阴影、圆角卡片会和源码风互相冲突。

### 误区 4：追求绝对一致的字体外观

跨机器、跨浏览器时，完全一致很难。

更实际的目标应该是：

- 保持同一种视觉语言
- 保持接近的阅读感
- 保持稳定的回退策略

---

## 10. 最后给你的直接建议

如果你现在就要在另一台 Mac 的项目里复用，我建议你直接做下面三步：

1. 在全局 `:root` 里定义：

```css
--mono: ui-monospace, Consolas, monospace;
```

2. 把主要文本展示区域改成：

```css
font: 14px/1.72 var(--mono);
white-space: pre-wrap;
color: #000;
```

3. 把路径、工具名、时间戳、标签等运行信息也统一切到 `var(--mono)`

这样做出来的效果，就会非常接近 `circleloop` 当前这种“原始 md 源码风”的感觉。

---

## 11. 相关代码位置

如果你之后还想回头对照当前项目的真实实现，可以看这些文件：

- 字体变量定义：[index.css](file:///Users/bytedance/Desktop/1400/circleloop/src/index.css#L14-L18)
- `code` 与单宽基础样式：[index.css](file:///Users/bytedance/Desktop/1400/circleloop/src/index.css#L97-L109)
- 消息正文样式：[App.css](file:///Users/bytedance/Desktop/1400/circleloop/src/App.css#L669-L673)
- 单宽工具类：[App.css](file:///Users/bytedance/Desktop/1400/circleloop/src/App.css#L520-L522)
- 工具名字体：[App.css](file:///Users/bytedance/Desktop/1400/circleloop/src/App.css#L947-L950)
- 菜单项单宽样式：[App.css](file:///Users/bytedance/Desktop/1400/circleloop/src/App.css#L190-L201)
- tooltip 单宽样式：[App.css](file:///Users/bytedance/Desktop/1400/circleloop/src/App.css#L653-L666)

这份文档的目标不是替代代码，而是让你以后能在别的项目里快速复用同样的风格思路。
