# From a boot acknowledgement to interactive diagnostics

LinuxPhone began with an audit of the community's Pixel 6 Nura and postmarketOS work, followed by firmware A2 compatibility and recovery research. Early temporary boots returned Fastboot's “Booting OKAY”. That only confirmed the transfer, not that Linux had reached userspace.

The team compared seven- and 27-second PID 1 probes. Restart timing provided indirect evidence, but neither probe alone proved a kernel or PID 1 path. Later diagnostics exposed a USB CDC ACM channel and kernel logs. Host device permissions and display initialization became separate problems to solve.

ND45 brought up native display diagnostics. NI-01 then exercised an interactive interface and five simultaneous touchscreen contacts on the physical phone. NI-02 added power observations and two separate Panfrost tests with verified GPU-rendered frames. Its software-rendered diagnostic interface did not become GPU-accelerated simply because those tests passed.

Battery model error -12, charging behaviour and the automatic post-boot verification remain open. NI-03 is in development. Its desktop plans have not been established by the NI-02 test.

The [engineering notes](redesign/engineering.md) distinguish observations from interpretations. The [historical audit](../AUDIT_REPORT.md) records the earlier risk assessment.
