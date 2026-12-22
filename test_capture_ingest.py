import tempfile, unittest
from pathlib import Path
from capture_ingest import merge_capture, write, records

class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.old=self.root/'old'; self.batch=self.root/'batch'; self.out=self.root/'out'
        self.rf=['source','id','page_id','price_usd']
        self.lf=['retrieved_utc','page_url','status','cards_parsed']
        self.a={'source':'Qayoda','id':'test-a','page_id':'page-a','price_usd':'100'}
        self.b={'source':'Qayoda','id':'test-b','page_id':'page-b','price_usd':'200'}
        self.la={'retrieved_utc':'2020-01-01T00:00:00+00:00','page_url':'page-a','status':'ok','cards_parsed':'1'}
        self.lb={'retrieved_utc':'2020-01-02T00:00:00+00:00','page_url':'page-b','status':'ok','cards_parsed':'1'}
        write(self.old/'qayoda.csv',self.rf,[self.a])
        write(self.old/'qayoda_pages.csv',self.lf,[self.la])
    def batch_files(self,rows,logs):
        write(self.batch/'qayoda.csv',self.rf,rows);write(self.batch/'qayoda_pages.csv',self.lf,logs)
    def merge(self):
        return merge_capture(self.old,self.batch,self.out,'Qayoda')
    def test_delta_and_archive_preservation(self):
        self.batch_files([self.b],[self.lb]);r=self.merge()
        self.assertEqual(r['new_ids'],1);self.assertEqual(records(self.out/'qayoda.csv')[1],[self.a,self.b])
        self.assertEqual(records(self.old/'qayoda.csv')[1],[self.a])
    def test_update_same_id(self):
        updated={**self.b,'id':'test-a'};self.batch_files([updated],[self.lb]);r=self.merge()
        self.assertEqual(r['new_ids'],0);self.assertEqual(r['revised_existing_rows'],1)
        self.assertEqual(records(self.out/'qayoda.csv')[1],[updated])
    def test_old_capture_rejected(self):
        self.batch_files([self.a],[self.la])
        with self.assertRaisesRegex(ValueError,'newer'):self.merge()
    def test_empty_capture_rejected(self):
        self.batch_files([],[self.lb])
        with self.assertRaisesRegex(ValueError,'empty'):self.merge()
    def test_unlinked_new_log_rejected(self):
        self.batch_files([self.a],[self.lb])
        with self.assertRaisesRegex(ValueError,'no listing rows'):self.merge()
    def test_wrong_source_rejected(self):
        self.batch_files([{**self.b,'source':'OLX'}],[self.lb])
        with self.assertRaisesRegex(ValueError,'wrong source'):self.merge()
    def test_future_rejected(self):
        self.batch_files([self.b],[{**self.lb,'retrieved_utc':'2999-01-01T00:00:00+00:00'}])
        with self.assertRaisesRegex(ValueError,'future'):self.merge()
    def test_unsuccessful_capture_rejected(self):
        self.batch_files([self.b],[{**self.lb,'status':'error'}])
        with self.assertRaisesRegex(ValueError,'no successful'):self.merge()
if __name__=='__main__':unittest.main(verbosity=2)
