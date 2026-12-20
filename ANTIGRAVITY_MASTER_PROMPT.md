# ForestGuard AI — SignalDNA Master Build Prompt & Design Principles

This document records the governing engineering and scientific-integrity requirements for **ForestGuard AI — SignalDNA** (OOTY HACKS 2026 — Mission 02: Beyond the Canopy + 12th Hour Bonus Mission: The Uncharted Signal).

## Core Principles
1. **Evidence-First Conservation Monitoring:** Decision-support only. Never autonomously manipulate wildlife, play predator deterrence audio, launch drones, or attempt autonomous fire suppression.
2. **Biological Signal DNA:** Every observation receives a structured multidimensional fingerprint (Audio DNA, Visual DNA, Ecological DNA, Recurrence DNA) while preserving original media and recording model/preprocessing versions.
3. **Open-Set Honesty:** Distinguish known species, potentially unfamiliar biological signals, environmental noise, and ambiguous observations. Unknown clusters (`UNKNOWN-###`) are unconfirmed pattern candidates — never announced as verified new species.
4. **Hardware & Sensor Realism:** Configurable hexagonal sensor grid (default 100 m camera / 300 m service planning assumptions, subject to site survey), explicit sensor limitations (PIR = motion only, ultrasonic = proximity only, sound-level = loudness only, GPS = node location).
5. **Human-in-the-Loop Governance:** Model activation requires explicit human approval and supports rollback; welfare alerts are "possible welfare concerns" (not diagnoses); drone requests require operator, permission, geofence, weather checks, and human approval; all critical actions are audit-logged.
6. **Real Adaption AI Integration:** Uses the official `adaption` Python SDK (`ADAPTION_API_KEY` on backend only) with cost confirmation and honest `CONNECT ADAPTION ACCOUNT` / `Not configured` state when absent.
