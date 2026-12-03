"""Momentum - a personal productivity manager.

A single, menu-driven application for task management, productivity
analysis and visual reporting.

Package layout
--------------
config      application paths and constants
errors      custom exception hierarchy
models      Task domain object, validation and scoring rules
storage     JSON persistence, backups and CSV import/export
manager     task service (CRUD, search, sort)
analytics   pandas based productivity metrics and insights
charts      matplotlib visualisations
reports     text summary and HTML dashboard
ui          console presentation and input helpers
app         menu driven application controller
seed        reproducible sample dataset
demo        scripted walkthrough that captures real output traces
"""

__version__ = "1.0.0"
__author__ = "Lakshay Sorout"
