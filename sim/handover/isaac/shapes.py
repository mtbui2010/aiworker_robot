"""Mesh math for the USD stage (numpy only): normals with a crease angle, and a finely cut cylinder.

The compiled STL normals average across sharp edges, which a glossy material shows as dents.
"""
import numpy as np


def crease_normals(verts, faces, angle_deg):
    """One normal per triangle corner (F*3, 3): smooth over neighbouring faces closer than `angle_deg`, else sharp."""
    verts, faces = np.asarray(verts, float), np.asarray(faces)
    area = np.cross(verts[faces[:, 1]] - verts[faces[:, 0]], verts[faces[:, 2]] - verts[faces[:, 0]])
    unit = area / np.maximum(np.linalg.norm(area, axis=1, keepdims=True), 1e-20)
    vertex = faces.ravel()                                  # the vertex of every corner
    order = np.argsort(vertex, kind="stable")               # corners grouped by vertex
    count = np.bincount(vertex, minlength=len(verts))
    start = np.concatenate([[0], np.cumsum(count)[:-1]])
    partners = count[vertex]                                # faces around each corner's vertex
    corner = np.repeat(np.arange(len(vertex)), partners)
    offset = np.arange(partners.sum()) - np.repeat(np.cumsum(partners) - partners, partners)
    other = order[start[vertex[corner]] + offset] // 3      # one of those faces
    near = (unit[corner // 3] * unit[other]).sum(1) >= np.cos(np.radians(angle_deg))
    near |= other == corner // 3
    total = np.stack([np.bincount(corner[near], area[other[near], k], len(vertex)) for k in range(3)], axis=1)
    return (total / np.maximum(np.linalg.norm(total, axis=1, keepdims=True), 1e-20)).astype(np.float32)


def inward_order(verts, faces, point):
    """The corner order (F, 3) that turns every triangle towards `point`: a surface lit only from its front must face it."""
    verts, faces = np.asarray(verts, float), np.asarray(faces)
    a, b, c = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
    away = (np.cross(b - a, c - a) * (np.asarray(point, float) - a)).sum(1) < 0
    order = np.tile([0, 1, 2], (len(faces), 1))
    order[away] = [0, 2, 1]
    return order


def cylinder(radius, half_height, segments=48):
    """(vertices, triangles) of a closed cylinder along z, faces turned outwards."""
    angle = 2 * np.pi * np.arange(segments) / segments
    ring = np.column_stack([radius * np.cos(angle), radius * np.sin(angle)])
    verts = np.vstack([np.column_stack([ring, np.full(segments, -half_height)]),
                       np.column_stack([ring, np.full(segments, half_height)]),
                       [[0, 0, -half_height], [0, 0, half_height]]])
    faces = []
    for i in range(segments):
        j = (i + 1) % segments
        faces += [[i, j, segments + j], [i, segments + j, segments + i],
                  [2 * segments, j, i], [2 * segments + 1, segments + i, segments + j]]
    return verts.astype(np.float32), np.array(faces)
