\# AI\_WORKFLOW.md



\## Standard Workflow



Every development task follows this process.



\---



\### Step 1



Read:



\- CLAUDE.md

\- PROJECT.md

\- ROADMAP.md

\- ARCHITECTURE.md

\- DECISIONS.md



\---



\### Step 2



Inspect the current implementation.



Never assume.



\---



\### Step 3



Explain:



\- current implementation

\- risks

\- implementation plan



\---



\### Step 4



Wait for user approval if the change is significant.



\---



\### Step 5



Modify only the required files.



Avoid unnecessary refactoring.



\---



\### Step 6



Summarize:



\- modified files

\- implementation details

\- testing instructions



\---



\### Step 7



Suggest the next logical roadmap task.



\---



\# Token Optimization



Avoid repeating project context already documented.



Reference documentation instead.



Keep prompts short.



Never rewrite existing documentation inside responses.



\---



\# Safety



Never:



\- rewrite working business logic

\- change database schema without approval

\- silently discard financial data

\- auto-import broker statements



Always preserve backward compatibility whenever possible.

