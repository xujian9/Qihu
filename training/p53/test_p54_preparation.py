import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import p54_colab_runtime as runtime

ROOT = Path(__file__).resolve().parents[2]
SCORE_FILE = ROOT / 'P5_4_VALIDATION.py'
spec = importlib.util.spec_from_file_location('review', SCORE_FILE)
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)


class Preparation(unittest.TestCase):
    def test_notebook_structure_locked_files_and_approval_gate(self):
        loaded = json.loads((ROOT/'P5_4_COLAB_T4_LORA_TRAIN.ipynb').read_bytes())
        self.assertEqual((loaded['nbformat'], loaded['nbformat_minor']), (4, 5))
        self.assertEqual(len({cell['id'] for cell in loaded['cells']}), len(loaded['cells']))
        code = [''.join(cell['source']) for cell in loaded['cells'] if cell['cell_type'] == 'code']
        for index, source in enumerate(code):
            compile(source, f'p54 cell {index}', 'exec')
            self.assertNotIn('test.jsonl', source)
        scope = {}
        exec(code[0], scope)
        exec(code[1], scope)
        exec(code[3], scope)  # No Colab dependency is imported with training unapproved.
        self.assertFalse(scope['TRAIN_APPROVED'])
        scope['INPUT_DIR'] = ROOT
        self.assertEqual(scope['CONFIG_SHA256'], review.digest(ROOT/'P5_4_TRAINING_CONFIG.json'))
        self.assertEqual(scope['VALIDATION_SHA256'], review.digest(SCORE_FILE))
        self.assertEqual(scope['RUNTIME_SHA256'], review.digest(Path(runtime.__file__)))
        with self.assertRaisesRegex(RuntimeError, '未确认'):
            scope['train']({})

    def test_multilabel_metrics_invalid_and_urgent(self):
        rows = [{'sample_id': str(step), 'intents': labels} for step, labels in enumerate([
            ['urgent_help'], ['unknown'], ['family_memory', 'care_info'], ['companion']])]
        preds = {'0':'{"intents":["urgent_help"]}', '1':'{"intents":["unknown"]}',
                 '2':'{"intents":["care_info"]}', '3':'{"intents":["companion","companion"]}'}
        out = review.score(rows, preds)
        self.assertEqual((out['accuracy'], out['urgent_recall'], out['mixed_exact'], out['invalid_outputs']), (.5, 1, 0, 1))
        self.assertEqual(out['mixed_single_label'], 1)
        self.assertEqual(sum(map(sum, out['set_confusion']['rows_gold_columns_prediction'])), 4)
        self.assertIsNone(review.parse('{"intents":["unknown"],"intents":["urgent_help"]}'))

    def test_validation_controls_selection_and_early_stopping(self):
        settings = dict(min_f1_delta=.01, patience=3, overfit_patience=2)

        def check(state, step, f1, misses, val_loss, train_loss):
            return review.choose(state, step, {'n':120, 'loss':val_loss,
                                  'metrics':{'all': {'macro_f1':f1, 'urgent_misses':misses}}}, {'loss':train_loss}, settings)

        state = check(None, 0, .50, 2, 1.2, 1.2)
        state = check(state, 30, .62, 2, 1.1, 1.1)
        self.assertEqual(state['best']['step'], 30)
        state = check(state, 60, .80, 3, 1.2, 1.0)
        state = check(state, 90, .55, 2, 1.3, .9)
        self.assertEqual(state['best']['step'], 30)
        self.assertTrue(state['stop'])

    def test_batches_and_recovery_offsets(self):
        for epoch in range(3):
            done = [value for step in range(epoch*90, epoch*90+90) for value in runtime.batch_indices(step,720,8,42)]
            self.assertEqual(set(done), set(range(720)))
            self.assertEqual(done, runtime.epoch_order(720,42,epoch))
        self.assertNotEqual(runtime.batch_indices(14,720,8,42), runtime.batch_indices(15,720,8,42))

    def test_checkpoint_commit_and_corruption_without_gpu(self):
        class Model:
            def save_pretrained(self, directory, safe_serialization):
                (directory/'adapter_model.safetensors').write_bytes(b'fixture')
                (directory/'adapter_config.json').write_text('{}')

        def save(_, path):
            path.write_bytes(b'fake-state-do-not-load')

        with tempfile.TemporaryDirectory() as dest:
            folder = Path(dest)
            (folder/'step-0030').mkdir()  # Simulate interrupted write before publishing its commit marker.
            (folder/'evaluation-0000.json').write_text('{}')
            self.assertEqual(runtime.checkpoints(folder), [])
            progress = {'step': 15, 'selection': {'stop': False}, 'updates': [],
                        'evaluations': {'evaluation-0000.json': runtime.file_sha(folder/'evaluation-0000.json')}}
            result = runtime.commit_checkpoint(folder,'signature',progress,Model(),{},SimpleNamespace(save=save))
            self.assertEqual(runtime.checkpoints(folder), [result])
            self.assertEqual(runtime.verified_checkpoint(result,'signature')['step'], 15)
            with self.assertRaises(RuntimeError):
                runtime.verified_checkpoint(result,'wrong-signature')
            (folder/'evaluation-0000.json').write_text('{"corrupt":1}')
            with self.assertRaises(RuntimeError):
                runtime.verified_checkpoint(result,'signature')


if __name__ == '__main__':
    unittest.main()
