#! /usr/bin/env python3

import argparse
import pathlib as p
import pickle
from collections import defaultdict
from dataclasses import dataclass
from typing import Protocol, Self, overload

"""
Amalgamate the outputs of kraken2, Gannon and Gambit
"""


@dataclass(slots=True)
class NodesRow:
    tax_id: int
    parent_tax_id: int
    rank: str
    species: str
    embl_code: int
    division_id: int
    inherited_div_flag: int
    genetic_code_id: int
    inherited_GC_flag: int
    mitochondrial_genetic_code_id: int
    inherited_MGC_flag: int
    genbank_hidden_flag: int
    hidden_subtree_root_flag: int
    comments: str = ""


class NodesReader:
    """
    Read the nodes.dmp file and return a dictionary of taxon_id to rank.
    """

    @dataclass(slots=True)
    class NodeData:
        nodes_data: list[NodesRow]
        ncbi_names: defaultdict[int, list[str]]

    def __init__(self, nodes_directory: p.Path | None) -> None:
        if nodes_directory is not None:
            self._nodes_dmp: p.Path | None = (
                nodes_directory / "nodes.dmp" if nodes_directory else None
            )
            self._citations_dmp: p.Path | None = (
                nodes_directory / "citations.dmp" if nodes_directory else None
            )
            self._names_dmp: p.Path | None = (
                nodes_directory / "names.dmp" if nodes_directory else None
            )
            self.node_data = NodesReader.NodeData(
                self._parse_nodes(), self._parse_names()
            )
        else:
            # This will be initialize later
            self.node_data = NodesReader.NodeData([], defaultdict(list))

    def save_nodes(self, output: p.Path):
        """Serialize the required nodes data to a pickle file for later use."""
        with output.open("wb") as pickel_output:
            pickle.dump(self.node_data, pickel_output, protocol=pickle.HIGHEST_PROTOCOL)

    @classmethod
    def load_nodes(cls, pickel_data: p.Path) -> Self:
        with pickel_data.open("rb") as pickel_input:
            node_data = pickle.loads(pickel_input.read())
        data = cls(None)
        data.node_data = node_data
        return data

    def get_nodes_data(self, taxid: int):
        return self.node_data.nodes_data[taxid]

    def _parse_names(self):
        """Parse the ncbi names file."""
        names_data = defaultdict(list)
        with self._names_dmp.open("r") as f:
            for line in f:
                row = [i.strip("\t|\n") for i in line.split("\t|\t")]
                for k, v in enumerate(row):
                    if v.isdigit():
                        row[k] = int(v)
                names_data[row[0]].append(row[1])
        return names_data

    def _parse_nodes(self):
        """Parse the nodes file for getting specific taxon information."""
        rows = []
        with self._nodes_dmp.open("r") as f:
            for line in f:
                row = [i.strip("\t|\n") for i in line.split("\t|\t")]
                for k, v in enumerate(row):
                    if v.isdigit():
                        row[k] = int(v)
                while row[0] and row[0] != len(rows):
                    rows.append(NodesRow(0, 0, "", "", 0, 0, 0, 0, 0, 0, 0, 0, 0, ""))
                n_row = NodesRow(*row)
                rows.append(n_row)
        return rows


class ToolProtocol(Protocol):
    """Protocol defining methods implemented by tool parsers."""

    @classmethod
    def read_data(cls, data: p.Path, nodes: NodesReader | None = None) -> Self: ...

    @property
    def ncbi_id(self) -> int: ...

    @property
    def predicted_rank(self) -> str: ...


class Conifer2Parser:
    """
    Parse for kraken2 output file.
    """

    def __init__(self, *args) -> None:
        self._species: str = args[0]
        self._taxon_name: str = args[1]
        self._taxid: int = args[2]
        self._reads: str = args[3]
        self._p25_conf: str = args[4]
        self._p50_conf: str = args[5]
        self._p75_conf: str = args[6]
        self._p25_rtl: str = args[7]
        self._p50_rtl: str = args[8]
        self._p75_rtl: str = args[9]

    @property
    def ncbi_id(self) -> int:
        return self._taxid

    @property
    def predicted_rank(self) -> str:
        return self._species

    @classmethod
    def read_data(cls, data: p.Path, nodes: NodesReader) -> Self:
        # TODO: confier does not directly state if something is a species,
        # so this will need to be derived from the nodes files.
        input_data = [i for i in data.read_text().split("\n") if i]
        for i in input_data[1:]:
            row_data = i.split("\t")
            for k, v in enumerate(row_data):
                if v.isdigit():
                    row_data[k] = int(v)
            rank = nodes.get_nodes_data(row_data[1]).rank
            if rank == "species":
                return cls(rank, *row_data)
            # TODO Multiple species identified will need to be handled
            # this code is temporary while implementing first parsers
            # May need conifer results
        return cls()


class GannonParser:
    """
    Parser for gannon tre file
    """

    def __init__(self, *args) -> None:
        self._rank: str = args[0]
        self._target: int = int(args[1])
        self._lineage: str = args[2]
        self._scientific_name: str = args[3]
        self._number_unique_matches: int = int(args[4])
        self._number_shared_matches: int = int(args[5])
        self._children: int = int(args[6])
        self._cumulative: int = int(args[7])
        self._cumulative_abundance: str = args[8]

    @classmethod
    def read_data(cls, data: p.Path) -> Self:
        # TODO may need to allow for multiple lowest order entries
        input_text = data.read_text().split("\n")[-2].split("\t")
        return cls(*input_text)

    @property
    def ncbi_id(self) -> int:
        return self._target

    @property
    def predicted_rank(self) -> str:
        return self._rank


class GambitParser:
    """
    Parser for extracting values from gambit.
    """

    def __init__(self, *args):
        self._query: str = args[0]
        self._predicted_name: str = args[1]
        self._predicted_rank: str = args[2]
        self._predicted_ncbi_id: int = int(args[3])
        self._predicted_threshold: None | str = args[4]
        self._closest_distance: None | str = args[5]
        self._closest_description: None | str = args[6]
        self._next_name: None | str = args[7]
        self._next_rank: None | str = args[8]
        self._next_ncbi_id: None | str = args[9]
        self._next_threshold: None | str = args[10]

    @property
    def predicted_rank(self) -> str:
        return self._predicted_rank

    @property
    def ncbi_id(self) -> int:
        return self._predicted_ncbi_id

    @classmethod
    def read_data(cls, data: p.Path) -> Self:
        input_text = [
            i if i else None for i in data.read_text().split("\n")[1].split(",")
        ]
        return cls(*input_text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    amalgamate_parser = subparsers.add_parser(
        "amalgamate", help="Amalgamate the outputs of kraken2, Gannon and Gambit"
    )
    amalgamate_parser.add_argument("gambit", type=p.Path, help="Gambit path.")
    amalgamate_parser.add_argument("gannon", type=p.Path, help="Gannon path.")
    amalgamate_parser.add_argument("conifer", type=p.Path, help="conifer path.")
    # Nodes needs to be compressed or optimized then cached as parsing takes some time
    amalgamate_parser.add_argument("nodes", type=p.Path, help="Nodes pickeled file.")

    prep_nodes_parser = subparsers.add_parser(
        "prep-nodes", help="Prepare the nodes.dmp file for use in amalgamation"
    )
    prep_nodes_parser.add_argument("nodes", type=p.Path, help="Nodes directory")
    prep_nodes_parser.add_argument(
        "--output", type=p.Path, help="Output pickle path.", required=True
    )

    args = parser.parse_args()
    match args.command:
        case "amalgamate":
            args = parser.parse_args()

            gambit_data = GambitParser.read_data(args.gambit)
            print(gambit_data.ncbi_id)
            print(gambit_data.predicted_rank)
            gannon_data = GannonParser.read_data(args.gannon)
            print(gannon_data.ncbi_id)
            print(gannon_data.predicted_rank)

            nodes = NodesReader.load_nodes(args.nodes)

            conifer_data = Conifer2Parser.read_data(args.conifer, nodes)
            print(conifer_data.ncbi_id)
            print(conifer_data.predicted_rank)

        case "prep-nodes":
            NodesReader(args.nodes).save_nodes(args.output)
