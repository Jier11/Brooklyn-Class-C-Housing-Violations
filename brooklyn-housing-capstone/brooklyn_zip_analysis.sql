SELECT
    zip_code,
    COUNT(*) AS total_open_violations,
    COUNT(age_days) AS violations_with_usable_age,
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY age_days) AS median_age_days,
    COUNT(*) FILTER (WHERE age_days > 365) AS open_over_one_year,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE age_days > 365)
        / NULLIF(COUNT(age_days), 0),
        2
    ) AS pct_open_over_one_year
FROM public.brooklyn_class_c_violations
WHERE zip_code IS NOT NULL
GROUP BY zip_code
ORDER BY total_open_violations DESC, zip_code;