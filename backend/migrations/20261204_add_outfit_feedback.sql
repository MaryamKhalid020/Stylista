IF OBJECT_ID('dbo.OutfitFeedback', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.OutfitFeedback (
        FeedbackId int IDENTITY(1,1) NOT NULL PRIMARY KEY,
        UserId int NOT NULL,
        ItemKey nvarchar(400) NOT NULL,
        Liked bit NOT NULL,
        Occasion nvarchar(50) NULL,
        CreatedAt datetime NULL CONSTRAINT DF_OutfitFeedback_CreatedAt DEFAULT (getdate()),
        CONSTRAINT UQ_OutfitFeedback_User_Items UNIQUE (UserId, ItemKey)
    );
    CREATE INDEX IX_OutfitFeedback_UserId ON dbo.OutfitFeedback (UserId);
END;
