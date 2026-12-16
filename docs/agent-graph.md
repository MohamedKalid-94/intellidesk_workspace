# Agent graph

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	planner(planner)
	direct(direct)
	worker(worker)
	auditor(auditor)
	accept(accept)
	give_up(give_up)
	synthesizer(synthesizer)
	__end__([<p>__end__</p>]):::last
	__start__ -.-> direct;
	__start__ -.-> planner;
	accept -.-> synthesizer;
	accept -.-> worker;
	auditor -.-> accept;
	auditor -.-> give_up;
	auditor -.-> worker;
	give_up --> synthesizer;
	planner --> worker;
	worker --> auditor;
	direct --> __end__;
	synthesizer --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc

```
