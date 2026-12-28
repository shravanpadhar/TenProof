-- $1 query vector, $2 query text, $3 tickers TEXT[], $4 fiscal years INT[] or NULL, $5 limit
WITH pool AS (
  SELECT c.id, c.embedding, c.tsv FROM chunks c JOIN filings f USING (accession)
  WHERE f.ticker = ANY($3::text[])
    AND ($4::int[] IS NULL OR f.fiscal_year = ANY($4::int[]))
), dense AS (
  SELECT id, row_number() OVER (ORDER BY embedding <=> $1::vector) AS r
  FROM pool WHERE $1::vector IS NOT NULL AND embedding IS NOT NULL
  ORDER BY embedding <=> $1::vector LIMIT 30
), words AS (
  -- OR the words together: plainto_tsquery needs every word and misses most questions
  SELECT replace(plainto_tsquery('english', $2)::text, ' & ', ' | ')::tsquery AS q
), sparse AS (
  SELECT id, row_number() OVER (ORDER BY ts_rank_cd(tsv, q) DESC, id) AS r
  FROM pool, words WHERE tsv @@ q
  ORDER BY ts_rank_cd(tsv, q) DESC, id LIMIT 30
), fused AS (
  SELECT id, sum(1.0 / (60 + r)) AS score
  FROM (SELECT * FROM dense UNION ALL SELECT * FROM sparse) u GROUP BY id
)
SELECT c.id, c.section, c.content, f.ticker, f.form, f.fiscal_year, f.fiscal_period, f.url, fused.score
FROM fused JOIN chunks c USING (id) JOIN filings f USING (accession)
ORDER BY fused.score DESC, c.id LIMIT $5::int;
