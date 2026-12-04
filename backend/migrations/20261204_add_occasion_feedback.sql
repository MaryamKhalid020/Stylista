IF OBJECT_ID('dbo.OccasionFeedback', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.OccasionFeedback (
        FeedbackId int IDENTITY(1,1) NOT NULL PRIMARY KEY,
        UserId int NOT NULL,
        Occasion nvarchar(50) NOT NULL,
        ItemKey nvarchar(400) NOT NULL,
        Suitable bit NOT NULL,
        Template nvarchar(100) NULL,
        Style nvarchar(20) NULL,
        CategoryKey nvarchar(300) NULL,
        CreatedAt datetime NULL CONSTRAINT DF_OccasionFeedback_CreatedAt DEFAULT (getdate()),
        CONSTRAINT UQ_OccasionFeedback UNIQUE (UserId, Occasion, ItemKey)
    );
    CREATE INDEX IX_OccasionFeedback_UserId ON dbo.OccasionFeedback (UserId);
END;
