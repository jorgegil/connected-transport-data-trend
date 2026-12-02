-- 1. Core Dataset Table (maps to dcat:Dataset)
CREATE TABLE datasets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    identifier VARCHAR(255) UNIQUE NOT NULL,        -- dct:identifier (external or internal code)
    name VARCHAR(500) NOT NULL,                     -- dct:title
    alternate_name VARCHAR(500),                    -- dct:alternative
    abstract TEXT,                                  -- dct:abstract
    description TEXT,                               -- dct:description

    -- Denormalized Agent fields (kept inline to avoid an extra agents table)
    creator VARCHAR(255),                           -- dct:creator
    publisher VARCHAR(255),                         -- dct:publisher

    -- Geography, Time & Language
    country_of_origin CHAR(2),                      -- ISO 3166-1 alpha-2 (e.g., 'SE', 'US')
    spatial_coverage TEXT,                          -- dct:spatial (region name, WKT, or GeoJSON)
    temporal_coverage DATERANGE,                    -- dct:temporal (native Postgres date range)
    in_language VARCHAR(10),                        -- dct:language (ISO 639-1, e.g., 'sv', 'en')

    -- Lifecycle & Versioning
    version VARCHAR(50),                            -- dcat:version
    date_created TIMESTAMPTZ,                       -- dct:created
    date_published TIMESTAMPTZ,                     -- dct:issued

    -- Discovery & Access Rights
    keywords TEXT[],                                -- dcat:keyword (native Postgres array)
    url TEXT,                                       -- dcat:landingPage
    conditions_of_access VARCHAR(100),              -- dct:accessRights (e.g., 'public', 'restricted')
    license VARCHAR(255),                           -- dct:license (SPDX ID or license URI)
    acquire_license_page TEXT,                      -- odrl:hasPolicy / URL to request access

    -- Internal DB audit timestamps
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Index for fast keyword array searches
CREATE INDEX idx_datasets_keywords ON datasets USING GIN (keywords);
-- Index for temporal range queries
CREATE INDEX idx_datasets_temporal ON datasets USING GIST (temporal_coverage);


-- 2. Distributions Table (maps to dcat:Distribution / DataDownload)
CREATE TABLE distributions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    name VARCHAR(500),                              -- dct:title (e.g., '2026 Full Parquet Export')
    content_url TEXT NOT NULL,                      -- dcat:downloadURL / dcat:accessURL
    encoding_format VARCHAR(100),                   -- dcat:mediaType (IANA type, e.g., 'text/csv')
    content_size BIGINT,                            -- dcat:byteSize (stored in bytes)

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_distributions_dataset_id ON distributions(dataset_id);


-- 3. Variables & Methodology Table (maps to PropertyValue / variableMeasured)
CREATE TABLE dataset_variables (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    variable_measured VARCHAR(255) NOT NULL,        -- schema:variableMeasured
    measurement_technique TEXT,                     -- schema:measurementTechnique / prov:used
    measurement_method TEXT                         -- schema:measurementMethod / prov:Activity
);

CREATE INDEX idx_dataset_variables_dataset_id ON dataset_variables(dataset_id);

-- INSERT example
WITH new_dataset AS (
    INSERT INTO datasets (
        identifier,
        name,
        alternate_name,
        abstract,
        description,
        creator,
        publisher,
        country_of_origin,
        spatial_coverage,
        temporal_coverage,
        in_language,
        version,
        date_created,
        date_published,
        keywords,
        url,
        conditions_of_access,
        license,
        acquire_license_page
    ) VALUES (
        'se-smhi-temp-2026',
        'Swedish Coastal Water Temperatures',
        'Kusttemperaturer Sverige',
        'Hourly sea surface temperature measurements from coastal monitoring stations.',
        'Aggregated quality-controlled temperature logs collected across Swedish coastal buoys.',
        'SMHI Oceanography Unit',
        'Swedish Meteorological and Hydrological Institute (SMHI)',
        'SE',
        'Sweden (Baltic Sea & Kattegat)',
        '[2020-01-01, 2026-11-01]', -- Inclusive start and end dates
        'sv',
        '2.1.0',
        '2020-01-15T08:00:00+01:00',
        '2026-11-05T12:00:00+01:00',
        ARRAY['oceanography', 'temperature', 'baltic-sea', 'climate'],
        'https://smhi.se',
        'public',
        'CC-BY-4.0',
        'https://creativecommons.org'
    )
    RETURNING id
),
inserted_distributions AS (
    INSERT INTO distributions (dataset_id, name, content_url, encoding_format, content_size)
    SELECT
        id,
        v.name,
        v.content_url,
        v.encoding_format,
        v.content_size
    FROM new_dataset
    CROSS JOIN (VALUES
        ('Full Historical CSV Archive', 'https://example.org', 'text/csv', 524288000),
        ('Optimized Parquet Partition', 'https://example.org', 'application/vnd.apache.parquet', 104857600)
    ) AS v(name, content_url, encoding_format, content_size)
)
INSERT INTO dataset_variables (dataset_id, variable_measured, measurement_technique, measurement_method)
SELECT
    id,
    v.variable_measured,
    v.measurement_technique,
    v.measurement_method
FROM new_dataset
CROSS JOIN (VALUES
    ('sea_surface_temperature', 'In-situ buoy thermistor sensor', 'ISO 17025 calibrated automated logging at 1m depth'),
    ('salinity', 'Conductivity-Temperature-Depth (CTD) probe', 'Practical Salinity Scale 1978 (PSS-78)')
) AS v(variable_measured, measurement_technique, measurement_method);

-- SELECT example
SELECT
    d.identifier,
    d.name,
    d.publisher,
    d.license,
    d.keywords,
    lower(d.temporal_coverage) AS start_date,
    upper(d.temporal_coverage) AS end_date,
    COALESCE(
        (SELECT jsonb_agg(jsonb_build_object(
            'name', dist.name,
            'content_url', dist.content_url,
            'encoding_format', dist.encoding_format,
            'content_size_mb', ROUND(dist.content_size / 1048576.0, 2)
        ))
        FROM distributions dist WHERE dist.dataset_id = d.id),
        '[]'::jsonb
    ) AS distributions,
    COALESCE(
        (SELECT jsonb_agg(jsonb_build_object(
            'variable', var.variable_measured,
            'technique', var.measurement_technique,
            'method', var.measurement_method
        ))
        FROM dataset_variables var WHERE var.dataset_id = d.id),
        '[]'::jsonb
    ) AS variables
FROM datasets d
WHERE d.identifier = 'se-smhi-temp-2026';

SELECT
    identifier,
    name,
    publisher,
    temporal_coverage
FROM datasets
WHERE
    -- Matches any dataset containing the 'temperature' keyword
    keywords @> ARRAY['temperature']
    -- Matches any dataset whose coverage overlaps with the year 2025
    AND temporal_coverage && '[2025-01-01, 2025-12-31]'::daterange
    AND conditions_of_access = 'public';
