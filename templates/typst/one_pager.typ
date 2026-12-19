#set page(width: 960pt, height: 540pt, margin: (x:44pt, y:28pt))
#set text(font: ("Noto Sans SC", "Microsoft YaHei"), size:14pt, lang:"zh", fill:rgb("19292b"))
#set par(leading:0.62em, spacing:0pt)
#let green = rgb("126344")
#let grey = rgb("506466")
#let warm = rgb("914a24")
#let rule() = line(length:100%, stroke:0.8pt+rgb("c5d8cf"))
#let head(title, original) = [
  #text(size:26pt,weight:"bold")[#title]
  #v(12pt)
  #text(size:14pt,fill:grey)[#original]
  #v(15pt)
  #rule()
  #v(15pt)
]
// Adjust column weights for figures and equations. Use separate rows for offline and online stages.
#let row(..cells, widths:auto, gap:18pt) = grid(
  columns:if widths == auto {cells.pos().len()} else {widths},
  column-gutter:gap, ..cells.pos())
#let label(title, ink:green) = text(size:17pt,fill:ink,weight:"bold",title)
#let panel(title, body, tint:rgb("eff6f2"), h:242pt) = block(
  width:100%,height:h,fill:tint,inset:14pt)[
  #label(title)
  #v(15pt)
  #body
]
#let eq(body) = align(center,text(size:18pt,fill:green,body))
#let note(body) = text(size:13pt,fill:grey,body)
#let stat(body) = text(size:20pt,weight:"bold",fill:green,body)
#let evidence(title, body, ink:green) = [
  #label(title,ink:ink)
  #v(14pt)
  #body
]
#let split() = [#v(18pt)#rule()#v(18pt)]

// Layout example only. Replace with verified figures, variables and results.
#head[作者 年份｜从观测误差到控制命令][English paper title]
#row(widths:(1fr,1.25fr,1fr),
  panel[观测量][
    #block(width:100%,height:128pt,stroke:0.6pt+grey)[
      #align(center+horizon)[原图或机制示意]
    ]
    #v(12pt)
    #note[测量值 $y$　目标值 $r$]
  ],
  panel[误差与控制律][
    目标偏差
    #v(10pt)
    #eq[$e = r - y$]
    #v(19pt)
    比例控制
    #v(10pt)
    #eq[$u = K_p e$]
    #v(15pt)
    #note[$K_p$ 比例增益　$u$ 控制量]
  ],
  panel[输出限幅][
    执行器上限 $U$
    #v(18pt)
    #eq[$abs(u) <= U$]
    #v(20pt)
    #note[饱和区间与响应边界]
  ],
)
#split()
#row(
  evidence[验证证据][#stat[基线 → 结果] #v(10pt) #note[单位 · 工况 · 分母]],
  evidence(ink:warm)[成立边界][假设 · 失效条件],
  evidence[研究启发 · 笔记推断][可验证的改动与指标],
)
