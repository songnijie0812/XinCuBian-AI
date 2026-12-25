"""V2.4 transport boundary: private upload and own-video comment management.

No OAuth setup or live execution at import. A separately authorized YouTube
Data API v3 client is injected by the caller. No public publishing, automated
bulk posting or arbitrary-channel operations.
"""
import hashlib
import json
from pathlib import Path

from agent_production import digest, file_digest, load_json, write_json


class YouTubeSkills:
    def __init__(self, service, channel_id, media_factory=None):
        if not isinstance(channel_id,str) or not channel_id.strip():
            raise ValueError("需要明確指定已授權的頻道 ID")
        self.service=service
        self.channel_id=channel_id
        self.media_factory=media_factory or self._media

    @classmethod
    def for_configured_channel(cls, service, media_factory=None):
        """Bind an already-authorized service to the configured channel and verify it.
        This neither creates OAuth credentials nor performs writes.
        """
        from agent_policy import load_policy
        skill=cls(service,load_policy()["youtube_channel_id"],media_factory)
        skill.verify_channel()
        return skill

    @staticmethod
    def _media(path):
        from googleapiclient.http import MediaFileUpload
        return MediaFileUpload(str(path),mimetype="video/mp4",resumable=False)

    def verify_channel(self):
        result=self.service.channels().list(part="id",mine=True,maxResults=50).execute(num_retries=0)
        ids={x["id"] for x in result.get("items",[])}
        if ids != {self.channel_id}:
            raise PermissionError("OAuth 頻道不符或無法唯一確認，停止操作。")

    def verify_video(self, video_id):
        self.verify_channel()
        result=self.service.videos().list(part="snippet",id=video_id).execute(num_retries=0)
        if not any(x.get("id")==video_id and x.get("snippet",{}).get("channelId")==self.channel_id
                   for x in result.get("items",[])):
            raise PermissionError("只允許操作已授權頻道的影片。")

    def upload_manifest(self, folder, title, description, made_for_kids):
        folder=Path(folder)
        receipt=load_json(folder/"render_receipt.json")
        path=folder/"video.mp4"
        if receipt.get("status")!="awaiting_final_video_review" or receipt.get("published") is not False:
            raise ValueError("影片必須來自正式影片待看片流程")
        if receipt.get("sha256")!=file_digest(path):
            raise ValueError("影片已修改，必須重新驗收")
        if not isinstance(title,str) or not title.strip() or len(title)>100:
            raise ValueError("影片標題不合法")
        if not isinstance(description,str) or len(description)>4500 or type(made_for_kids) is not bool:
            raise ValueError("請確認影片說明與兒童向分類")
        return {"video_sha256":receipt["sha256"],"storyboard_sha256":receipt["storyboard_sha256"],
                "channel_id":self.channel_id,"body":{"snippet":{"title":title.strip(),
                    "description":description.strip()+"\n本影片為 AI 生成畫面與語音，內容需以主管機關資訊為準。",
                    "categoryId":"27"},"status":{"privacyStatus":"private","selfDeclaredMadeForKids":made_for_kids}}}

    def upload_private(self, folder, title, description, made_for_kids, *, approval):
        """One explicitly reviewed asset and exact metadata; no retry on uncertain writes."""
        folder=Path(folder)
        manifest=self.upload_manifest(folder,title,description,made_for_kids)
        if approval!=digest(manifest):
            raise PermissionError("需先人工看完整影片並明確確認本次私人上傳核對碼")
        self.verify_channel()
        marker=folder/"youtube_upload_attempt.json"
        if marker.exists():
            raise RuntimeError("已有上傳嘗試紀錄。請先從 YouTube Studio 核對，禁止自動重複上傳。")
        # Exclusive creation prevents parallel writes; marker persists on ambiguous timeout.
        with marker.open("x",encoding="utf-8") as f:
            json.dump({"status":"started","manifest":manifest},f,ensure_ascii=False)
        result=self.service.videos().insert(part="snippet,status",body=manifest["body"],
                                            media_body=self.media_factory(folder/"video.mp4")).execute(num_retries=0)
        if not result.get("id"):
            raise RuntimeError("上傳結果無影片 ID；須人工核對")
        write_json(marker,{"status":"uploaded","manifest":manifest,"video_id":result["id"],
                           "reported_privacy":result.get("status",{}).get("privacyStatus")})
        return result["id"]

    def list_comments(self, video_id, limit=20):
        self.verify_video(video_id)
        if not 1<=limit<=20: raise ValueError("留言讀取上限為20筆")
        result=self.service.commentThreads().list(part="snippet",videoId=video_id,
            maxResults=limit,textFormat="plainText",order="time").execute(num_retries=0)
        comments=[]
        for item in result.get("items",[]):
            c=item.get("snippet",{}).get("topLevelComment",{})
            s=c.get("snippet",{})
            # No author names, profiles or user IDs. Do not write the raw text to disk.
            if c.get("id") and s.get("videoId")==video_id:
                comments.append({"id":c["id"],"text":str(s.get("textDisplay",""))[:1000],
                                 "video_id":video_id})
        return comments

    def reply_manifest(self, video_id, comment_id, text):
        if not isinstance(text,str) or not text.strip() or len(text)>500:
            raise ValueError("回覆文字不合法")
        return {"channel_id":self.channel_id,"video_id":video_id,
                "parent_id":comment_id,"text":text.strip()}

    def post_reviewed_reply(self, video_id, comment_id, text, *, approval, journal):
        """Exactly one reviewed reply; no automatic bulk operation."""
        manifest=self.reply_manifest(video_id,comment_id,text)
        if approval!=digest(manifest):
            raise PermissionError("需人工確認本次留言及回覆文字")
        self.verify_video(video_id)
        result=self.service.comments().list(part="snippet",id=comment_id,textFormat="plainText").execute(num_retries=0)
        if not any(x.get("id")==comment_id and x.get("snippet",{}).get("videoId")==video_id
                   and not x.get("snippet",{}).get("parentId") for x in result.get("items",[])):
            raise PermissionError("留言不屬於指定影片或不是頂層留言")
        folder=Path(journal);folder.mkdir(parents=True,exist_ok=True)
        name=hashlib.sha256((self.channel_id+"\n"+comment_id).encode()).hexdigest()
        attempt=folder/(name+".json")
        # Do not include raw comment text in persistent journal.
        with attempt.open("x",encoding="utf-8") as f:
            json.dump({"status":"started","approval_digest":approval},f)
        result=self.service.comments().insert(part="snippet",body={"snippet":{"parentId":comment_id,
            "textOriginal":manifest["text"]}}).execute(num_retries=0)
        if not result.get("id"):
            raise RuntimeError("留言寫入結果不明，禁止重試")
        write_json(attempt,{"status":"posted","approval_digest":approval})
        return result["id"]
