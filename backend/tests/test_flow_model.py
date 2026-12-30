import torch

from app.seed.operation_nila import generate_synthetic_flow_cases
from app.services.intelligence.flow_dataset import generate_pair_examples
from app.services.intelligence.flow_features import EDGE_FEATURE_DIM, FEATURE_DIM, NUMERIC_FIELDS
from app.services.intelligence.flow_model import (
    FlowSAGEEncoder,
    FlowSAGEModel,
    PairScorer,
    TypedMeanSAGEConv,
    graph_to_tensor,
)
from app.services.intelligence.flow_training import (
    load_model_artifact,
    seed_training,
    train_flow_model,
)


def test_typed_graphsage_encoder_outputs_expected_embedding_dimension():
    case = generate_synthetic_flow_cases(cases_per_template=1)[0]
    graph_tensor = graph_to_tensor(case.graph)
    input_dim = FEATURE_DIM + len(NUMERIC_FIELDS)
    encoder = FlowSAGEEncoder(
        input_dim=input_dim,
        hidden_dim=12,
        embedding_dim=7,
        edge_dim=EDGE_FEATURE_DIM,
    )
    embeddings = encoder(graph_tensor)
    assert embeddings.shape == (len(graph_tensor.node_ids), 7)
    assert embeddings.device.type == "cpu"


def test_mean_neighbour_aggregation_uses_average_and_keeps_self_path():
    layer = TypedMeanSAGEConv(1, 1, edge_channels=1, relation_count=1)
    with torch.no_grad():
        layer.self_linear.weight.fill_(2.0)
        layer.self_linear.bias.zero_()
        layer.relation_linears[0].weight.copy_(torch.tensor([[1.0, 0.0]]))
        layer.relation_linears[0].bias.zero_()
    features = torch.tensor([[2.0], [4.0], [10.0]])
    edge_index = torch.tensor([[0, 1], [2, 2]], dtype=torch.long)
    edge_types = torch.tensor([0, 0], dtype=torch.long)
    edge_features = torch.zeros((2, 1))
    output = layer(features, edge_index, edge_types, edge_features)
    assert output[2, 0].item() == 23.0  # self: 10*2; neighbor mean: (2+4)/2


def test_pair_scorer_shapes_probabilities_and_supports_backward_pass():
    scorer = PairScorer(embedding_dim=5, hidden_dim=9, dropout=0.0)
    embeddings = torch.randn((4, 5), requires_grad=True)
    pairs = torch.tensor([[0, 1], [2, 3], [0, 3]], dtype=torch.long)
    probabilities = scorer(embeddings, pairs)
    assert probabilities.shape == (3,)
    assert torch.all((probabilities >= 0.0) & (probabilities <= 1.0))
    loss = torch.nn.functional.binary_cross_entropy(probabilities, torch.tensor([1.0, 0.0, 1.0]))
    loss.backward()
    assert embeddings.grad is not None
    assert torch.isfinite(embeddings.grad).all()
    assert scorer.network[0].weight.grad is not None


def test_model_forward_and_backward_with_m1_1_graph_and_pairs():
    case = generate_synthetic_flow_cases(cases_per_template=1)[0]
    graph_tensor = graph_to_tensor(case.graph)
    examples = generate_pair_examples(case)
    index = {node_id: i for i, node_id in enumerate(graph_tensor.node_ids)}
    pairs = torch.tensor(
        [(index[item.left_node_id], index[item.right_node_id]) for item in examples], dtype=torch.long
    )
    labels = torch.tensor([item.label for item in examples], dtype=torch.float32)
    model = FlowSAGEModel(hidden_dim=10, embedding_dim=6, dropout=0.0)
    probabilities = model.score_pairs(graph_tensor, pairs)
    assert probabilities.shape == labels.shape
    torch.nn.functional.binary_cross_entropy(probabilities, labels).backward()
    assert model.encoder.conv1.self_linear.weight.grad is not None
    assert any(layer.weight.grad is not None for layer in model.encoder.conv1.relation_linears)


def test_fixed_seed_reproduces_initialization_training_and_artifact_predictions(tmp_path):
    cases = generate_synthetic_flow_cases(cases_per_template=1, seed=810)
    seed_training(27)
    first_init = FlowSAGEModel(hidden_dim=8, embedding_dim=4, dropout=0.0)
    seed_training(27)
    second_init = FlowSAGEModel(hidden_dim=8, embedding_dim=4, dropout=0.0)
    assert all(
        torch.equal(first_init.state_dict()[key], second_init.state_dict()[key])
        for key in first_init.state_dict()
    )

    first = train_flow_model(
        cases,
        tmp_path / "first",
        seed=31,
        hidden_dim=8,
        embedding_dim=4,
        dropout=0.0,
        max_epochs=2,
        patience=2,
    )
    second = train_flow_model(
        cases,
        tmp_path / "second",
        seed=31,
        hidden_dim=8,
        embedding_dim=4,
        dropout=0.0,
        max_epochs=2,
        patience=2,
    )
    assert all(
        torch.equal(first.model.state_dict()[key], second.model.state_dict()[key])
        for key in first.model.state_dict()
    )

    loaded, metadata = load_model_artifact(tmp_path / "first")
    case = cases[0]
    graph_tensor = graph_to_tensor(case.graph)
    example = generate_pair_examples(case)[0]
    index = {node_id: i for i, node_id in enumerate(graph_tensor.node_ids)}
    pair = torch.tensor([[index[example.left_node_id], index[example.right_node_id]]], dtype=torch.long)
    first.model.eval()
    with torch.no_grad():
        before = first.model.score_pairs(graph_tensor, pair)
        after = loaded.score_pairs(graph_tensor, pair)
    assert torch.equal(before, after)
    assert metadata["feature_schema_version"] == "aegis-flow-node-v1"
    assert metadata["embedding_dimension"] == 4
    assert metadata["seed"] == 31
    import hashlib
    assert metadata["artifact_sha256"] == hashlib.sha256(
        (tmp_path / "first" / metadata["weights_file"]).read_bytes()
    ).hexdigest()
    assert metadata["training_configuration"]["test_split_used"] is False
