# 🚀 SupplyMind-AI

An AI-powered supply chain analytics platform built on the AdventureWorks database.

SupplyMind-AI integrates data engineering, machine learning, and business intelligence to help organizations make smarter decisions about inventory, demand forecasting, customer segmentation, and product recommendations.

---

# 📌 Project Overview

SupplyMind-AI transforms raw operational data from AdventureWorks into actionable business insights through an end-to-end AI pipeline.

The project demonstrates how modern data engineering and machine learning techniques can be combined to improve supply chain decision-making.

---

# 🎯 Objectives

- Predict future product demand
- Optimize inventory levels
- Identify customer segments
- Recommend related products
- Build a reusable ETL pipeline
- Develop an AI-ready data warehouse

---

# ✨ Features

- PostgreSQL database integration
- Automated ETL pipeline
- Data validation and profiling
- Data preprocessing
- Exploratory Data Analysis (EDA)
- Feature engineering
- Demand Forecasting
- Inventory Optimization
- Customer Segmentation
- Product Recommendation
- Modular Python architecture

---

# 🛠️ Tech Stack

| Category | Technologies |
|-----------|--------------|
| Language | Python 3 |
| Database | PostgreSQL |
| SQL | PostgreSQL SQL |
| Data Processing | Pandas, NumPy |
| Machine Learning | Scikit-learn |
| Visualization | Matplotlib, Plotly |
| Notebook | Jupyter Notebook |
| Version Control | Git & GitHub |

---

# 📂 Project Structure

```text
SupplyMind-AI
│
├── database
│   ├── connection.py
│   ├── sql
│   ├── data
│   │   ├── raw
│   │   └── processed
│
├── scripts
│   ├── etl.py
│   ├── run_etl.py
│   ├── process_data.py
│   ├── profile_data.py
│   ├── validate_data.py
│
├── notebooks
│
├── docs
│
├── reports
│
└── README.md
```

---

# 🗄️ Database

Dataset: AdventureWorks

Main Tables:

- Production.Product
- Production.ProductInventory
- Sales.Customer
- Sales.SalesOrderHeader
- Sales.SalesOrderDetail
- Sales.SalesTerritory

Database documentation:

- ER Diagram
- Data Dictionary

---

# 🔄 ETL Pipeline

```
AdventureWorks
      │
      ▼
 SQL Extraction
      │
      ▼
 Raw CSV Files
      │
      ▼
 Data Cleaning
      │
      ▼
 Processed Data
      │
      ▼
 Feature Engineering
      │
      ▼
 AI Models
```

---

# 🤖 AI Modules

## 1. Demand Forecasting

Predict future product demand using historical sales data.

### Input

- Historical sales
- Product information
- Inventory levels

### Output

- Forecasted demand
- Confidence score

---

## 2. Inventory Optimization

Recommend inventory actions.

### Output

- Reorder alerts
- Stock shortage prediction
- Overstock detection

---

## 3. Customer Segmentation

Cluster customers based on purchasing behavior.

Possible algorithms:

- K-Means
- Hierarchical Clustering

---

## 4. Product Recommendation

Recommend products frequently purchased together.

Possible techniques:

- Association Rules
- Collaborative Filtering

---

# 📊 Reports

The project automatically generates:

- Raw datasets
- Processed datasets
- Data profiles
- Validation reports
- Exploratory analysis
- Feature datasets

---

# 📈 Future Improvements

- FastAPI backend
- Interactive dashboard
- Docker deployment
- CI/CD pipeline
- Real-time demand prediction
- Cloud deployment (AWS/Azure)

---

# 👩‍💻 Author

Reem AbuBakr

Computer and Information Science

Misr International University

---

# 📄 License

MIT License

# SupplyMind-AI System Architecture

```
                        PostgreSQL
                    (AdventureWorks)
                           │
                           ▼
                  SQL Extraction Layer
                           │
                           ▼
                  Raw Data (CSV Files)
                           │
                           ▼
                  Data Processing Layer
        ┌──────────────────────────────────┐
        │ Remove duplicates                │
        │ Handle missing values            │
        │ Convert data types               │
        │ Validate datasets                │
        └──────────────────────────────────┘
                           │
                           ▼
                  Feature Engineering
                           │
      ┌──────────────┬──────────────┬──────────────┐
      ▼              ▼              ▼              ▼
 Demand Forecast  Inventory      Customer      Recommendation
                  Optimization   Segmentation
      │              │              │              │
      └──────────────┴──────────────┴──────────────┘
                           │
                           ▼
                     Business Dashboard
```