# Vox Observatory

Infrastructure intelligence for the Vox Aeterna ecosystem.

## Overview

Vox Observatory is an independent, modular infrastructure
monitoring, historical analytics and reporting platform.

Its purpose is to provide accurate, measurable operational
intelligence across development and production environments.

## Current capabilities

- Automated system metrics collection.
- CPU, memory, disk and network statistics.
- Restic repository statistics.
- Historical SQLite storage.
- Transaction-consistent database backups.
- Headless graphical report generation.
- Integration with external infrastructure notifications.

## Technology

- Python
- SQLite
- psutil
- Matplotlib
- Jinja2
- systemd

## Design principles

- Accuracy before appearance.
- Lightweight and modular architecture.
- Independent, testable components.
- Secure credential management.
- Reproducible engineering evidence.
- No fabricated metrics.
- No unnecessary external service dependencies.

## Development status

Version: 0.1.0-dev

The initial metrics collection and graphical rendering
components are operational in the development environment.

Automated report delivery, advanced analytics, multi-server
monitoring and the live dashboard remain under development.

## Ecosystem

Vox Observatory is independent of Vox Server and must not
become a mandatory dependency of the media distribution
service.

## Licence

Pending maintainer decision.
