-- SupplyMind-AI results schema (matches database/erd/ai_erd.dml)
-- Created by scripts/load_ai_results.py; safe to run repeatedly.

CREATE SCHEMA IF NOT EXISTS ai;

CREATE TABLE IF NOT EXISTS ai.aimodel (
    modelid        SERIAL PRIMARY KEY,
    name           VARCHAR(100) NOT NULL,
    purpose        VARCHAR(200) NOT NULL,
    algorithm      VARCHAR(200) NOT NULL,
    version        VARCHAR(50)  NOT NULL,
    status         VARCHAR(30)  NOT NULL,
    trainingdate   TIMESTAMP,
    lastinference  TIMESTAMP,
    createdat      TIMESTAMP DEFAULT NOW(),
    updatedat      TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ai.prediction (
    predictionid    SERIAL PRIMARY KEY,
    modelid         INT NOT NULL REFERENCES ai.aimodel(modelid),
    predictiontype  VARCHAR(50) NOT NULL,
    confidencescore NUMERIC(6, 4),
    generatedat     TIMESTAMP DEFAULT NOW(),
    status          VARCHAR(30)
);

CREATE TABLE IF NOT EXISTS ai.modelmetric (
    metricid       SERIAL PRIMARY KEY,
    modelid        INT NOT NULL REFERENCES ai.aimodel(modelid),
    metricname     VARCHAR(100) NOT NULL,
    metricvalue    NUMERIC,
    evaluationdate TIMESTAMP DEFAULT NOW(),
    dataset        VARCHAR(50),
    notes          VARCHAR(500)
);

CREATE TABLE IF NOT EXISTS ai.featurestore (
    featureid        SERIAL PRIMARY KEY,
    featurename      VARCHAR(100) NOT NULL UNIQUE,
    description      VARCHAR(500),
    sourcetable      VARCHAR(100) NOT NULL,
    datatype         VARCHAR(30),
    refreshfrequency VARCHAR(30),
    isactive         BOOLEAN DEFAULT TRUE,
    createdat        TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ai.modelfeature (
    modelid    INT REFERENCES ai.aimodel(modelid),
    featureid  INT REFERENCES ai.featurestore(featureid),
    importance NUMERIC,
    PRIMARY KEY (modelid, featureid)
);

CREATE TABLE IF NOT EXISTS ai.demandforecast (
    forecastid       SERIAL PRIMARY KEY,
    predictionid     INT NOT NULL REFERENCES ai.prediction(predictionid),
    productid        INT NOT NULL,
    forecastdate     DATE,
    forecastquantity NUMERIC,
    lowerbound       NUMERIC,
    upperbound       NUMERIC,
    actualquantity   NUMERIC,
    createdat        TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ai.inventoryrecommendation (
    recommendationid SERIAL PRIMARY KEY,
    predictionid     INT NOT NULL REFERENCES ai.prediction(predictionid),
    productid        INT NOT NULL,
    currentstock     INT NOT NULL,
    forecastdemand   NUMERIC NOT NULL,
    recommendedorder INT NOT NULL,
    priority         VARCHAR(20) NOT NULL,
    reason           VARCHAR(500),
    createdat        TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ai.customersegment (
    segmentid         SERIAL PRIMARY KEY,
    predictionid      INT NOT NULL REFERENCES ai.prediction(predictionid),
    customerid        INT NOT NULL,
    segmentname       VARCHAR(100) NOT NULL,
    clusternumber     INT,
    lifetimevalue     NUMERIC,
    purchasefrequency NUMERIC,
    recency           INT,
    churnrisk         NUMERIC(6, 4),
    createdat         TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ai.productrecommendation (
    recommendationid     SERIAL PRIMARY KEY,
    predictionid         INT NOT NULL REFERENCES ai.prediction(predictionid),
    productid            INT NOT NULL,
    recommendedproductid INT NOT NULL,
    recommendationscore  NUMERIC,
    reason               VARCHAR(500),
    createdat            TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ai.aialert (
    alertid      SERIAL PRIMARY KEY,
    predictionid INT NOT NULL REFERENCES ai.prediction(predictionid),
    alerttype    VARCHAR(50) NOT NULL,
    severity     VARCHAR(20) NOT NULL,
    title        VARCHAR(300) NOT NULL,
    description  TEXT,
    status       VARCHAR(20) DEFAULT 'Open',
    createdat    TIMESTAMP DEFAULT NOW(),
    resolvedat   TIMESTAMP
);
