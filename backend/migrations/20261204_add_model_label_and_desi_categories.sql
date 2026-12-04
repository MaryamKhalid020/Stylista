IF COL_LENGTH('dbo.ClothingItems', 'ModelLabel') IS NULL
    ALTER TABLE dbo.ClothingItems ADD ModelLabel nvarchar(50) NULL;

MERGE dbo.ClothingCategories AS target
USING (VALUES
    ('Lehenga'), ('Saree'), ('Saree Blouse'), ('Gown'), ('Sherwani'), ('Kurta (Men)'),
    ('Khussa'), ('Waistcoat'), ('Petticoat'), ('Palazzo'), ('Suit')
) AS source (CategoryName)
ON target.CategoryName = source.CategoryName
WHEN NOT MATCHED THEN INSERT (CategoryName) VALUES (source.CategoryName);
