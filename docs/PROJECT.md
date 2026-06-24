\# Apex Portfolio OS



\## Vision



Apex Portfolio OS is a professional portfolio management platform designed for long-term investors and active traders.



The goal is \*\*not\*\* to build another stock tracker.



The goal is to build a complete Portfolio Operating System that allows users to:



\- Track investments

\- Analyze performance

\- Understand portfolio risk

\- Compare against benchmarks

\- Reconcile broker statements

\- Manage cash movements

\- Import data from multiple brokers

\- Make better investment decisions



The product should feel closer to a Bloomberg Terminal or institutional portfolio management software than to a consumer investing app.



\---



\# Product Philosophy



Every feature must satisfy at least one of the following:



\- Reduce manual work

\- Improve investment decisions

\- Increase transparency

\- Reduce portfolio management friction

\- Improve data quality



If a feature does not create meaningful value for investors, it should not be added.



\---



\# Design Philosophy



The interface should prioritize:



\- Clarity

\- Information density

\- Fast scanning

\- Consistency

\- Professional appearance



Avoid:



\- Unnecessary animations

\- Decorative widgets

\- Oversized cards

\- Empty whitespace

\- Duplicate information



Every screen should answer a question.



Example:



Dashboard

→ "How is my portfolio doing today?"



Portfolio

→ "What do I own?"



Analytics

→ "How am I performing?"



Import

→ "Does my portfolio match my broker?"



\---



\# Development Principles



Always prefer:



\- Small focused changes

\- Reusable components

\- Separation of concerns

\- Predictable architecture



Never rewrite working business logic unless required.



UI improvements should not change calculations.



Portfolio calculations must remain deterministic.



\---



\# Architecture Rules



Views should only render UI.



Services contain business logic.



Database layer owns persistence.



Components are reusable UI elements.



Styles remain centralized.



No business logic inside views.



\---



\# Import Philosophy



Broker imports are safety-critical.



Rules:



\- Never auto-import.

\- Always show a preview.

\- Allow user confirmation.

\- Unknown rows must never be discarded.

\- Every parsed row must remain visible.



The objective is broker reconciliation, not only transaction import.



\---



\# AI Collaboration Rules



Before making changes:



1\. Read PROJECT.md

2\. Read ROADMAP.md

3\. Read ARCHITECTURE.md

4\. Read TASK.md



Then:



\- Inspect the current implementation.

\- Explain the implementation plan.

\- Wait for approval if the change is significant.

\- Modify only the necessary files.

\- Summarize all modified files.

\- Explain how to test.



\---



\# Code Quality



Prefer readability over cleverness.



Avoid duplication.



Keep functions focused.



Document complex logic.



Do not introduce unnecessary dependencies.



\---



\# Long-Term Vision



Apex Portfolio OS should eventually support:



\- Multiple brokers

\- Israeli market

\- US market

\- Automatic broker reconciliation

\- Portfolio intelligence

\- Benchmark analysis

\- AI investment insights

\- Hebrew and English UI

\- Cloud synchronization

\- SaaS deployment

