"""Tensor boundaries for A creation and independent verification; CPU only."""
from copy import deepcopy
import hashlib

from .model_io import load_local_cpu,load_candidate,check_snapshot,write_candidate_snapshot
from .transfer import (A_LAYERS,BLOCK_KEY,EMBEDDING_KEYS,assign_exact_state,target_config,transfer_plan,
                       tensor_bytes,validate_cpu_t5)
from .workspace import need,publish


def tensor_record(key,source_key,tensor):
    return {'key':key,'source_key':source_key,'shape':list(tensor.shape),'dtype':str(tensor.dtype),
            'sha256':hashlib.sha256(tensor_bytes(tensor)).hexdigest()}


def tensor_groups(mapping):
    groups={}
    for key in mapping:
        if key in EMBEDDING_KEYS-{'shared.weight'}:continue
        match=BLOCK_KEY.fullmatch(key)
        group=f'{match[1]}.block.{match[2]}' if match else key
        groups.setdefault(group,[]).append(key)
    return groups


def create_a(workspace,handoff,checkpoint,progress=None):
    import torch
    from transformers import T5ForConditionalGeneration
    from safetensors.torch import load_file,save_file
    source = load_local_cpu(handoff['model_folder'])
    validate_cpu_t5(source)
    need(source.config.num_layers == source.config.num_decoder_layers == 12,'Nguồn A cần12/12')
    with torch.random.fork_rng(devices=[]),torch.device('cpu'):
        target = T5ForConditionalGeneration(target_config(source,A_LAYERS,A_LAYERS))
    mapping = transfer_plan(source,target)
    state = source.state_dict()
    groups=tensor_groups(mapping);units=list(groups)
    def validate(index,payload,folder):
        keys=groups[units[index]]
        need(payload == {'tensors':[tensor_record(k,mapping[k],state[mapping[k]]) for k in keys]},
             'Checkpoint block khác nguồn/mapping/dtype')
        saved = load_file(str(folder/'tensor.safetensors'),device='cpu')
        need(set(saved) == set(keys),'Checkpoint block thừa/thiếu tensor')
        for key in keys:
            tensor=state[mapping[key]]
            need(saved[key].dtype == tensor.dtype and saved[key].shape == tensor.shape
                 and tensor_bytes(saved[key]) == tensor_bytes(tensor),'Checkpoint tensor không đúng bytes nguồn')
    checkpoint.bind_units(units,validate)
    checkpoint.boundary()
    for group in units[checkpoint.cursor:]:
        keys=groups[group]
        payload={'tensors':[tensor_record(k,mapping[k],state[mapping[k]]) for k in keys]}
        checkpoint.commit(payload,blob_writer=lambda path,ks=keys:save_file(
            {k:state[mapping[k]].detach().contiguous().clone() for k in ks},str(path)))
        if progress:progress(checkpoint.cursor,len(units),group)
        checkpoint.boundary()
    def write(folder):
        copied={}
        for r in checkpoint.records:
            copied.update(load_file(str(workspace.path(r['folder_ref']+'/tensor.safetensors')),device='cpu'))
        for key in EMBEDDING_KEYS-{'shared.weight'}:copied[key]=copied['shared.weight']
        assign_exact_state(target,copied);target.eval()
        write_candidate_snapshot(workspace,handoff,source,target,folder)
    checkpoint.finish('candidate',write)
    return workspace.pin('candidate/manifest.json')


def verify_a(workspace,handoff,checkpoint,binding,progress=None):
    source=load_local_cpu(handoff['model_folder']);candidate=load_candidate(workspace,handoff)
    mapping=transfer_plan(source,candidate)
    src,dst=source.state_dict(),candidate.state_dict()
    m=check_snapshot(workspace,handoff)
    groups=tensor_groups(mapping);units=list(groups)
    def validate(index,payload,folder):
        need(payload == {'tensors':[{'key':k,'source_key':mapping[k],**m['tensors'][k]} for k in groups[units[index]]]},
             'Checkpoint kiểm block sai mapping/inventory')
    checkpoint.bind_units(units,validate);checkpoint.boundary()
    for group in units[checkpoint.cursor:]:
        for key in groups[group]:
            need(dst[key].dtype == src[mapping[key]].dtype and tensor_bytes(dst[key]) == tensor_bytes(src[mapping[key]]),
                 'Giá trị/dtype khác nguồn mapping: '+key)
        checkpoint.commit({'tensors':[tensor_record(k,mapping[k],dst[k]) for k in groups[group]]})
        if progress:progress(checkpoint.cursor,len(units),group)
        checkpoint.boundary()
    report={'schema_version':1,'kind':'phase03-official-copy-verification','synthetic':workspace.synthetic,
            'candidate':workspace.pin('candidate/manifest.json'),'source_handoff':handoff['handoff_pin'],
            'teacher_handoff_verified':True,'copy_verification':deepcopy(m['copy_verification']),
            'binding':binding,'quality_evaluated':False,'resources_benchmarked':False}
    checkpoint.finish('verification',lambda folder:publish(folder/'report.json',report))
    return workspace.pin('verification/report.json')
