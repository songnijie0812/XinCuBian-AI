"""Offline transport tests with a fake authorized YouTube API; no real account."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from agent_production import digest, file_digest, write_json
from agent_youtube import YouTubeSkills

class Request:
    def __init__(self,result):self.result=result
    def execute(self,**kw):return self.result

class Fake:
    def __init__(self):self.uploads=[];self.replies=[];self.channel="channel";self.owner="channel"
    def channels(self):
        return SimpleNamespace(list=lambda **kw:Request({"items":[{"id":self.channel}]}))
    def videos(self):
        def insert(**kw):
            self.uploads.append(kw);return Request({"id":"video","status":{"privacyStatus":"private"}})
        return SimpleNamespace(list=lambda **kw:Request({"items":[{"id":"video","snippet":{"channelId":self.owner}}]}),insert=insert)
    def comments(self):
        def insert(**kw):
            self.replies.append(kw);return Request({"id":"reply"})
        return SimpleNamespace(list=lambda **kw:Request({"items":[{"id":"comment","snippet":{"videoId":"video"}}]}),insert=insert)
    def commentThreads(self):
        return SimpleNamespace(list=lambda **kw:Request({"items":[{"snippet":{"topLevelComment":{"id":"comment","snippet":{"videoId":"video","textDisplay":"Thanks","authorDisplayName":"fixture"}}}}]}))

class Tests(unittest.TestCase):
    def test_configured_channel_check(self):
        from agent_policy import load_policy
        api=Fake()
        with self.assertRaises(PermissionError):
            YouTubeSkills.for_configured_channel(api)
        api.channel=load_policy()["youtube_channel_id"]
        skill=YouTubeSkills.for_configured_channel(api)
        self.assertEqual(skill.channel_id,"UCzX0Q1PM2p71x6fV1TnJJNw")
        self.assertEqual(api.uploads,[])
        self.assertEqual(api.replies,[])

    def test_upload_private_only_once(self):
        api=Fake(); skill=YouTubeSkills(api,"channel",lambda path:"mock")
        with tempfile.TemporaryDirectory() as t:
            folder=Path(t);p=folder/"video.mp4";p.write_bytes(b"mock")
            write_json(folder/"render_receipt.json",{"sha256":file_digest(p),"storyboard_sha256":"fixture","published":False,"status":"awaiting_final_video_review"})
            approval=digest(skill.upload_manifest(folder,"Title","desc",False))
            with self.assertRaises(PermissionError):
                skill.upload_private(folder,"Title","desc",False,approval="wrong")
            self.assertEqual(api.uploads,[])
            self.assertEqual(skill.upload_private(folder,"Title","desc",False,approval=approval),"video")
            self.assertEqual(api.uploads[0]["body"]["status"]["privacyStatus"],"private")
            with self.assertRaises(RuntimeError):
                skill.upload_private(folder,"Title","desc",False,approval=approval)
            self.assertEqual(len(api.uploads),1)
    def test_foreign_channel(self):
        api=Fake();api.owner="other"
        with self.assertRaises(PermissionError):
            YouTubeSkills(api,"channel").list_comments("video")
    def test_no_author_data(self):
        skill=YouTubeSkills(Fake(),"channel")
        self.assertEqual(skill.list_comments("video"),[{"id":"comment","text":"Thanks","video_id":"video"}])
    def test_reply_requires_review_and_deduplication(self):
        api=Fake();skill=YouTubeSkills(api,"channel")
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(PermissionError):
                skill.post_reviewed_reply("video","comment","Thanks!",approval="wrong",journal=t)
            approval=digest(skill.reply_manifest("video","comment","Thanks!"))
            self.assertEqual(skill.post_reviewed_reply("video","comment","Thanks!",approval=approval,journal=t),"reply")
            with self.assertRaises(FileExistsError):
                skill.post_reviewed_reply("video","comment","Thanks!",approval=approval,journal=t)
            self.assertEqual(len(api.replies),1)
if __name__=="__main__":unittest.main()
